"""Authoritative standalone WP1 pipeline; safe data and audit data are separate."""
import argparse
import json
import shutil
from pathlib import Path
import pandas as pd
from . import __version__
from .data_loader import load_datasets, load_table, sha256
from .data_validation import validate_tables, FEATURES, KEYS
from .data_cleaning import clean_datasets
from .text_preprocessing import clean_text
from .skill_extraction import parse_skills, extract_resume_skills, source_skills_only, resource
from .provenance import build_safe_datasets
from .reporting import write_json, generate_reports


def verify_outputs(output_dir):
    root=Path(output_dir)
    manifest=json.loads((root/'config/dataset_manifest.json').read_text(encoding='utf8'))
    tables={}
    for entry in manifest['files']:
        p=root/entry['path']
        if sha256(p)!=entry['sha256']:raise ValueError(f'Fingerprint mismatch: {p.name}')
        df=load_table(p)
        if len(df)!=entry['rows'] or list(df)!=entry['columns']:raise ValueError(f'Schema or row-count mismatch: {p.name}')
        if {c:str(df[c].dtype) for c in df}!=entry['dtypes']:raise ValueError(f'Dtype mismatch: {p.name}')
        keys=entry['primary_key']
        if keys and (df.duplicated(keys).any() or df[keys].isna().any().any() or df[keys].astype('string').apply(lambda s:s.str.strip().eq('').any()).any()):raise ValueError(f'Invalid primary key: {p.name}')
        for c in df:
            if c.endswith('_json'):
                for v in df[c]:
                    obj=json.loads(v)
                    if not isinstance(obj,list):raise ValueError('JSON field is not a list')
        tables[p.stem]=df
    cv=tables['cv_provenance_safe'];job=tables['job_provenance_safe'];m=tables['matches_positive_only']
    if not m.candidate_id.isin(cv.candidate_id).all() or not m.job_id.isin(job.job_id).all():raise ValueError('Invalid foreign key')
    from .data_validation import model_features, LABELS
    if not set(m.label_strength).issubset(LABELS):raise ValueError('Invalid positive-only labels')
    for kind,df in [('cv',cv),('job',job)]:
        if list(model_features(df,kind))!=FEATURES[kind]:raise ValueError('Feature contract changed')
        if not model_features(df,kind).equals(tables[kind+'_model_inputs']):raise ValueError('Model projection values changed')
        if kind+'_cleaned' in tables:
            key=KEYS[kind][0]
            if list(df[key])!=list(tables[kind+'_cleaned'][key]):raise ValueError('Clean/safe membership changed')
    if cv.years_experience.astype('string').ne('').any() or cv.education_level.ne('').any():raise ValueError('Unknown candidate facts were fabricated')
    return {'status':'PASS','files_verified':len(manifest['files']),'row_counts':{'cv':len(cv),'job':len(job),'matches':len(m)},'checks':['hashes','schemas','dtypes','JSON','keys','foreign_keys','feature_allowlists','unknown_semantics']}


def run_pipeline(input_dir, output_dir, reports=True):
    source=Path(input_dir).resolve();out=Path(output_dir).resolve()
    if source==out or source.is_relative_to(out/'data/processed'):
        raise ValueError('Input and output paths must be separate')
    for folder in ['data/processed','reports','config']:(out/folder).mkdir(parents=True,exist_ok=True)
    rep=out/'reports';processed=out/'data/processed'
    inputs={f'{name}.csv':{'sha256':sha256(source/f'{name}.csv'),'bytes':(source/f'{name}.csv').stat().st_size} for name in ['cv','job','matches']}
    raw=load_datasets(source)
    raw_quality=validate_tables(**raw)
    write_json(rep/'raw_data_quality.json',raw_quality)
    clean,log,quarantine=clean_datasets(raw)
    quality=validate_tables(**clean)
    pd.DataFrame(log).to_csv(rep/'Cleaning_Log.csv',index=False)
    write_json(rep/'data_quality.json',quality)
    issues=[i for r in quality['datasets'].values() for i in r['issues']]
    pd.DataFrame(issues,columns=['dataset','source_index','kind','column','record_id']).to_csv(rep/'data_quality_flags.csv',index=False)
    for name,df in quarantine.items():
        if len(df):df.to_parquet(processed/f'{name}_quarantine.parquet',index=False)
    if not quality['valid']:
        write_json(rep/'pipeline_status.json',{'status':'FAILED','reason':quality['errors']})
        raise ValueError(f"Cannot hand off ambiguous data: {quality['errors']}")
    # Original columns remain unchanged; processed variants are additional.
    for name,col in [('cv','resume_text'),('job','job_description')]:
        clean[name][col+'_processed']=clean[name][col].map(clean_text)
        def normalize(value):
            try:return json.dumps(parse_skills(value),ensure_ascii=False)
            except ValueError:return '[]'
        clean[name]['normalized_skills_json']=clean[name].clean_skills.map(normalize)
        bad_indices = {i['source_index'] for i in quality['datasets'][name]['issues'] if i['kind'] == 'malformed_skills'}
        clean[name]['normalized_skills_status']=['invalid_source_flagged' if i in bad_indices else 'parsed_source_claim_unverified' for i in clean[name].index]
    safe,provenance=build_safe_datasets(clean)
    datasets={f'{name}_cleaned':df for name,df in clean.items()}
    datasets.update(safe)
    entries=[]
    for name,df in datasets.items():
        p=processed/(name+('.parquet' if name.endswith('_cleaned') else '.csv'))
        if p.suffix=='.parquet':df.to_parquet(p,index=False)
        else:df.to_csv(p,index=False,encoding='utf-8-sig',na_rep='')
        disk=load_table(p)
        if p.suffix=='.parquet' and not df.equals(disk):raise ValueError('Parquet round-trip changed source values')
        kind='matches' if name.startswith('matches') else 'cv' if name.startswith('cv') else 'job'
        for key in KEYS[kind]:
            if list(df[key])!=list(disk[key]):raise ValueError('Identifier round-trip changed values')
        entries.append({'path':p.relative_to(out).as_posix(),'bytes':p.stat().st_size,'sha256':sha256(p),'rows':len(disk),'columns':list(disk),'dtypes':{c:str(disk[c].dtype) for c in disk},'primary_key':KEYS[kind],
            'foreign_keys':{'candidate_id':'cv.candidate_id','job_id':'job.job_id'} if kind=='matches' else {},'allowed_usage':'audit_only' if name.endswith('_cleaned') or name.endswith('_flags') else 'conditional_prototype; model features only through allowlists',
            'provenance_restrictions':'unverified source; no independent qualification or outcome ground truth','schema_version':'1.0.0','transformation_version':__version__})
    manifest={'dataset_version':'1.0.0','sources':inputs,'source_identifiers':'Supplied original CSVs; upstream source and license unverified','null_semantics':{'source':'all raw CSV fields strings; empty source cell preserved as empty string; literal NA/null retained','safe_csv':'empty education_level and years_experience mean unknown; statuses explicit','parquet':'source strings preserved; added processed columns documented'},'files':entries}
    write_json(out/'config/dataset_manifest.json',manifest)
    write_json(out/'config/data_schema.json',{'version':'1.0.0','files':{e['path']: {k:e[k] for k in ['columns','dtypes','primary_key','foreign_keys']} for e in entries},'model_features':FEATURES})
    write_json(rep/'D16_provenance_audit.json',provenance)
    write_json(out/'handoff_metadata.json',{'schema_version':'1.0.0','authoritative_files':{k:v for k,v in [('candidate','data/processed/cv_provenance_safe.csv'),('job','data/processed/job_provenance_safe.csv'),('observations','data/processed/matches_positive_only.csv')]},'model_features':FEATURES,
        'deprecated':'D12 *_prepared, *_preprocessed and matches_model_safe are audit/history only; never operational model inputs','candidate_unknowns':['education_level','years_experience'],
        'input_text_policy':'candidate_text_processed is only Skills-section claims; objective metadata excluded; no second incompatible preprocessing',
        'actual_downstream_execution':'not run; downstream code preserved in combined notebook only; requires raw/composite data and ranking state; schema adapters tested instead'})
    # Preserve pre-existing independently completed templates; generated suggestions
    # live in a separate diagnostic file so reruns never overwrite human work.
    sample=clean['cv'].sample(n=min(60,len(clean['cv'])),random_state=42)
    annotation=[];diagnostic=[]
    for i,(_,r) in enumerate(sample.iterrows()):
        predicted=extract_resume_skills(r.resume_text)
        silver=source_skills_only(r.resume_text)
        annotation.append({'candidate_id':r.candidate_id,'resume_text':r.resume_text,'split':'development' if i<30 else 'held_out_for_future_review','gold_skills_json':'','gold_education':'','gold_years_experience':'','annotator_id':'','annotation_provenance':'UNANNOTATED','review_status':'PENDING','adjudicator_id':''})
        diagnostic.append({'candidate_id':r.candidate_id,'predicted_skills_json':json.dumps(predicted),'silver_explicit_json':json.dumps(silver),'prediction_only_json':json.dumps(sorted(set(predicted)-set(silver))),'silver_only_json':json.dumps(sorted(set(silver)-set(predicted))),'evaluation_provenance':'source-derived silver; not independent labels'})
    template=rep/'human_review_template.csv'
    if not template.exists():pd.DataFrame(annotation).to_csv(template,index=False,encoding='utf-8-sig')
    pd.DataFrame(diagnostic).to_csv(rep/'review_60_diagnostic.csv',index=False,encoding='utf-8-sig')
    write_json(rep/'skill_quality_audit.json',{'review_rows':len(sample),'seed':42,'human_approved_rows':0,'independent_gold_count':0,'annotation_evidence':'No completed human labels supplied; generated templates are blank','ai_annotations':'none authored as reference labels; automated lexical diagnostics only','independent_metrics':None})
    if reports:generate_reports(raw,clean,quality,provenance,rep)
    result=verify_outputs(out)
    for name,entry in inputs.items():
        if sha256(source/name)!=entry['sha256']:raise ValueError('Original input changed')
    result['input_preservation']='PASS';result['source_counts']={k:len(v) for k,v in raw.items()};result['clean_counts']={k:len(v) for k,v in clean.items()}
    write_json(rep/'pipeline_status.json',result)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir',type=Path,default=Path('data/raw'))
    parser.add_argument('--output-dir',type=Path,default=Path('.'))
    parser.add_argument('--no-reports',action='store_true')
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args(argv)
    try:
        result=verify_outputs(args.output_dir) if args.verify_only else run_pipeline(args.input_dir,args.output_dir,not args.no_reports)
    except Exception as exc:
        print(json.dumps({'status':'FAILED','error':f'{type(exc).__name__}: {exc}'}));return 1
    print(json.dumps(result));return 0


if __name__=='__main__':raise SystemExit(main())
