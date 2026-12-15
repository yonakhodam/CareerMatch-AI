from pathlib import Path
import zipfile,io,csv,json,collections
root=Path(__file__).resolve().parents[1]
def read(w,name):
    return list(csv.DictReader((root/'research'/w/(name+'.csv')).open(encoding='utf8')))
def generate():
    data=[]
    for w,n in [('wp2','model_comparison'),('wp3','model_comparison'),('wp3','ablation_results')]:
        for a in read(w,n):
            if w=='wp2' and (a['method']!='tfidf' or a['population']!='all_assigned_with_observed_positive'):continue
            if n=='model_comparison' and w=='wp3' and (not a['population'].startswith('full_assigned_observed') or a['method'] not in ['wp2_tfidf','selected_wp3','wp2_semantic','skill_only']):continue
            if n=='ablation_results' and a['mode']!='fixed_weight_renormalized':continue
            data.append([a['split'],w+' / '+a.get('method',a.get('variant')),a['n_evaluated']+'/'+a['n_assigned']]+[format(float(a[k]),'.6f') for k in ['Precision@10','Recall@10','Hit@10','NDCG@10','MRR@20']])
    return data
if __name__=='__main__':
    (root/'frontend/app/metrics.json').write_text(json.dumps(generate(),indent=2))
