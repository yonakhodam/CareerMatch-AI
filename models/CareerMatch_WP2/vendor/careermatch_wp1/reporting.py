"""Reproducible descriptive analysis and readable English technical reports."""
import json
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .skill_extraction import parse_skills
from .data_validation import KEYS, RESTRICTED


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False, default=str), encoding="utf8")


def dictionary(tables, directory):
    rows=[]
    for name, df in tables.items():
        for col in df:
            s=df[col]
            numeric=pd.to_numeric(s,errors='coerce')
            role='primary key' if col in KEYS[name] else 'source field'
            if name=='matches' and col in KEYS[name]: role='foreign key; pair primary key'
            restriction='audit only; potentially derived or contaminated' if col in RESTRICTED or col in {'education_text','experience_text','years_required','job_text','clean_skills','clean_skills_json'} else 'source metadata; provenance unverified'
            rows.append({'dataset':name,'column':col,'storage_dtype':str(s.dtype),'logical_type':'identifier_string' if col in KEYS[name] else 'json_list' if col in {'embedding','clean_skills','clean_skills_json'} else 'numeric_string' if numeric.notna().all() else 'text',
                'rows':len(df),'null_count':int(s.isna().sum()),'empty_count':int(s.astype('string').str.strip().eq('').sum()),'unique_count':int(s.nunique(dropna=False)),
                'key_role':role,'usage':restriction,'source':f'supplied {name}.csv; original upstream origin/license unverified'})
    result=pd.DataFrame(rows)
    result.to_csv(directory/'data_dictionary.csv',index=False,encoding='utf8')
    write_json(directory/'data_dictionary.json',rows)
    return result


def export_dictionary_xlsx(report_dir):
    """Portable fallback for installations without the optional Codex JS runtime.

    The release workbook is authored with the artifact library. This fallback
    reproduces the same data in ordinary standalone Python installations.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    rows=json.loads((Path(report_dir)/'data_dictionary.json').read_text(encoding='utf8'))
    wb=Workbook();wb.remove(wb.active)
    columns=['column','logical_type','key_role','rows','null_count','empty_count','unique_count','usage']
    for kind in ['cv','job','matches']:
        ws=wb.create_sheet(kind.upper());ws.merge_cells('A1:H1');ws['A1']=f'CareerMatch WP1 | {kind} data dictionary'
        ws['A1'].font=Font(size=18,bold=True,color='FFFFFF');ws['A1'].fill=PatternFill('solid',fgColor='163653');ws.row_dimensions[1].height=34
        ws.merge_cells('A2:H2');ws['A2']=f'Source: supplied {kind}.csv; upstream construction and license unverified. IDs are strings.'
        for i,col in enumerate(columns,1):
            cell=ws.cell(4,i,col);cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='277C91')
        for n,row in enumerate([r for r in rows if r['dataset']==kind],5):
            ws.row_dimensions[n].height=58
            for i,col in enumerate(columns,1):
                cell=ws.cell(n,i,row[col]);cell.alignment=Alignment(wrap_text=True,vertical='center')
                if n%2:cell.fill=PatternFill('solid',fgColor='EDF3F7')
        for i,width in enumerate([28,24,24,12,12,12,12,52],1):ws.column_dimensions[get_column_letter(i)].width=width
        ws.freeze_panes='A5';ws.auto_filter.ref=f'A4:H{ws.max_row}'
    wb.save(Path(report_dir)/'Data_Dictionary.xlsx')


def make_pdf(path, title, paragraphs, figures=()):
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    styles=getSampleStyleSheet()
    styles['Title'].fontSize=24; styles['Title'].leading=29; styles['Title'].textColor=colors.HexColor('#163653')
    styles['BodyText'].fontSize=10.5; styles['BodyText'].leading=16; styles['BodyText'].spaceAfter=12
    story=[Paragraph(escape(title),styles['Title']),Spacer(1,20)]
    for heading,body in paragraphs:
        story.extend([Paragraph(escape(heading),styles['Heading2']),Paragraph(escape(body).replace('\n','<br/>'),styles['BodyText'])])
    for figure,caption in figures:
        story.extend([PageBreak(),Paragraph(escape(caption),styles['Heading2']),Image(str(figure),width=475,height=300),Spacer(1,16),Paragraph(escape('Descriptive source-data analysis; no model accuracy or independent validation is implied.'),styles['BodyText'])])
    def footer(canvas,doc):
        canvas.setFont('Helvetica',9);canvas.setFillColor(colors.HexColor('#526675'))
        canvas.drawString(44,28,'CareerMatch AI | WP1 | 09 December 2026');canvas.drawRightString(550,28,str(doc.page))
    SimpleDocTemplate(str(path),pagesize=(595,842),leftMargin=50,rightMargin=50,topMargin=45,bottomMargin=50).build(story,onFirstPage=footer,onLaterPages=footer)


def generate_reports(raw, clean, quality, provenance, report_dir):
    report_dir=Path(report_dir);figdir=report_dir/'figures';figdir.mkdir(parents=True,exist_ok=True)
    tabledir=report_dir/'tables';tabledir.mkdir(exist_ok=True)
    dictionary(raw,report_dir)
    export_dictionary_xlsx(report_dir)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.titleweight':'bold','figure.facecolor':'white','savefig.facecolor':'white'})
    plots=[];descriptions=[];summary={}
    def save(name,title,series,kind='hist',xlabel='Value'):
        fig,ax=plt.subplots(figsize=(9.5,6),layout='constrained')
        s=series.dropna()
        if kind=='bar':
            s.iloc[::-1].plot.barh(ax=ax,color='#277c91');ax.set_xlabel('Number of observations')
        else:
            ax.hist(s,bins=40,color='#277c91',edgecolor='white',linewidth=.4);ax.set_xlabel(xlabel);ax.set_ylabel('Number of observations')
        ax.set_title(title,pad=18);ax.grid(axis='x' if kind=='bar' else 'y',alpha=.15);ax.set_axisbelow(True)
        p=figdir/f'{name}.png';fig.savefig(p,dpi=180);fig.savefig(figdir/f'{name}.svg');plt.close(fig);plots.append((p,title))
        s.to_csv(tabledir/f'{name}.csv',header=True)
    for stage,tables in [('original',raw),('cleaned',clean)]:
        cv,job,matches=(tables[k] for k in ('cv','job','matches'))
        summary[stage]={k:{'rows':len(df),'exact_duplicates':int(df.duplicated().sum()),'duplicate_keys':int(df.duplicated(KEYS[k],keep=False).sum()),'columns':list(df)} for k,df in tables.items()}
        for name,df in tables.items():
            missing=pd.DataFrame({'null':df.isna().sum(),'empty_or_whitespace':df.astype('string').apply(lambda s:s.str.strip().eq('').sum())})
            missing.to_csv(tabledir/f'{stage}_{name}_missing.csv')
        if 'category' in job:
            save(f'{stage}_job_categories',f'{stage.title()} jobs by category',job.category.value_counts().head(18),'bar')
        for name,df,col in [('cv',cv,'resume_text'),('job',job,'job_description')]:
            lengths=df[col].str.len();save(f'{stage}_{name}_lengths',f'{stage.title()} {name} text length',lengths,xlabel='Characters')
            lengths.describe(percentiles=[.05,.5,.95]).to_csv(tabledir/f'{stage}_{name}_length_summary.csv')
        save(f'{stage}_matches_per_candidate',f'{stage.title()} matches per candidate',cv.candidate_id.map(matches.candidate_id.value_counts()).fillna(0),xlabel='Observed positive pairs')
        save(f'{stage}_matches_per_job',f'{stage.title()} matches per job',job.job_id.map(matches.job_id.value_counts()).fillna(0),xlabel='Observed positive pairs')
        save(f'{stage}_label_strength',f'{stage.title()} positive label strengths',matches.label_strength.value_counts(),'bar')
        counts=Counter()
        malformed=0
        for v in cv.clean_skills:
            try:counts.update(parse_skills(v))
            except ValueError:malformed+=1
        save(f'{stage}_skills',f'{stage.title()} source skill-list frequency (unverified)',pd.Series(dict(counts.most_common(18))),'bar')
        numeric=matches[[c for c in matches if c.endswith('_score') or c=='candidate_rank_pct']].apply(pd.to_numeric,errors='coerce')
        if 'final_score' in numeric:save(f'{stage}_final_score',f'{stage.title()} precomputed final_score',numeric.final_score,xlabel='Source score (not hiring probability)')
        corr=numeric.corr();corr.to_csv(tabledir/f'{stage}_score_correlations.csv')
        if not corr.empty:
            fig,ax=plt.subplots(figsize=(9.5,6),layout='constrained');im=ax.imshow(corr,vmin=-1,vmax=1,cmap='RdBu_r');ax.set_xticks(range(len(corr)),corr.columns,rotation=70,ha='right',fontsize=8);ax.set_yticks(range(len(corr)),corr.columns,fontsize=8);fig.colorbar(im,ax=ax,label='Pearson correlation');ax.set_title(f'{stage.title()} source score associations');p=figdir/f'{stage}_score_correlations.png';fig.savefig(p,dpi=180);plt.close(fig);plots.append((p,'Source score correlations are not independent validation'))
        summary[stage]['malformed_skill_lists']=malformed
        summary[stage]['label_counts']=matches.label_strength.value_counts().to_dict()
    write_json(report_dir/'dataset_overview.json',summary)
    flags=provenance['flags']
    paragraphs=[('Scope and data',f"All supplied records were analyzed: {len(raw['cv']):,} CVs, {len(raw['job']):,} jobs and {len(raw['matches']):,} observed pairs. Original and cleaned views are shown separately. No matching model was evaluated."),
       ('Cleaning comparison','Exact duplicates alone are removed. Conflicting identifiers are retained in audit tables and block operational handoff. Row counts and exclusions reconcile in Cleaning_Log.csv; missing source cells remain empty strings, with explicit schema metadata.'),
       ('Category balance and skill frequency',f"The {raw['job'].category.nunique()} job categories are relatively balanced: category counts range from {raw['job'].category.value_counts().min()} to {raw['job'].category.value_counts().max()}. Source skill frequencies and positive-pair coverage are uneven and may favor common terms or frequently observed jobs. Skill-list entries are unverified source claims."),
       ('Text and coverage','Text-length and match-degree distributions expose long composite records and unequal positive observation coverage. Missing pairs cannot be interpreted as candidate rejection. Original versus cleaned distributions coincide when no rows are removed.'),
       ('Scores and labels',f"Observed label populations: {provenance['label_counts']}. Score correlations describe associations among potentially jointly generated source scores; they do not establish causal relationships, prediction accuracy, or unbiased ground truth."),
       ('Composite source risk',f"Recomputed flags: {flags}. Target-position text and source years/education may encode job requirements. {flags['possible_objective_experience_conflict']} fresher/at-least co-occurrences are diagnostic flags, not adjudicated contradictions. A target title need not describe the candidate's existing qualifications."),
       ('Interpretation boundaries','No independently completed annotations or external construction documentation were supplied. No independent extraction precision, recall, F1, or matching accuracy is claimed. Fixed-seed templates and silver comparisons support later independent review.')]
    make_pdf(report_dir/'EDA_Report.pdf','CareerMatch WP1 exploratory data analysis',paragraphs,plots)
    counts={k:Counter(i['kind'] for i in v['issues']) for k,v in quality['datasets'].items()}
    make_pdf(report_dir/'Data_Quality_Report.pdf','CareerMatch WP1 data quality',[
       ('Method','All rows and columns are checked for schema, empty text, exact duplicates, conflicting keys, foreign keys, numeric validity, structured skill lists and disagreement between source skill columns. Invalid fields are flagged with source indices. Original values are never silently repaired.'),
       ('Full-dataset results',json.dumps({k:dict(v) for k,v in counts.items()})),
       ('Relationships',json.dumps(quality['relationships'])),('Provenance findings',json.dumps(flags)),
       ('Operational policy','Conflicting keys or orphan relationships fail the pipeline. Ambiguous source qualifications are excluded from model features. Exact duplicates are logged and removed only from cleaned tables. Whitespace-only and invalid source text remain audit flags, not inferred candidate facts.'),
       ('Scientific limitation','Dataset origin, original annotation authorship, redistribution license and score-generation process are not established by the supplied files. Pattern matching and synthetic tests cannot supply independent human labels.')])
    return summary
