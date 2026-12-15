import rows from '../app/metrics.json'
export function Performance({fa}:{fa:boolean}){
 return <section className="card p-5 space-y-5">
 <h1 className="text-3xl font-bold">{fa?'عملکرد مدل':'Model performance'}</h1>
 <p>{fa?'ارزیابی تاریخی پیش از دروازهٔ تطبیق روی افراد دارای ارتباط مثبت ثبت‌شده. نسبت تعداد ارزیابی‌شده به کل گروه نمایش داده شده است. این نتایج دقت استخدام نیست.':'Historical ranking before the gate. Evaluated candidates with observed positives / assigned. Unobserved pairs remain unknown. No independent hiring or relevance labels.'}</p>
 <div dir="ltr" lang="en" className="space-y-4">
 <p>9,544 resumes · 1,167 jobs · 122,560 observed associations · WP2 v3 / WP3 v1</p>
 {['validation','test'].map(s=><div key={s} className="overflow-auto" tabIndex={0}><table className="text-sm w-full tabular-nums"><caption className="text-start font-bold uppercase">{s} · full cohort · fixed-weight ablations below baselines</caption>
 <thead><tr>{['Source / method','n','Precision@10','Recall@10','Hit@10','NDCG@10','MRR@20'].map(k=><th key={k}>{k}</th>)}</tr></thead>
 <tbody>{rows.filter(a=>a[0]===s).map(a=><tr key={a[1]} className={a[1].includes('selected')?'bg-mint font-bold':''}>{a.slice(1).map((v,i)=><td key={i}>{v}</td>)}</tr>)}</tbody></table></div>)}
 <p>Test paired Δ NDCG@10 +0.000714 [−0.012061, +0.009212]. No established superiority. “semantic” in ablation denotes TF-IDF. Historical Test exposure limits inference.</p>
 <p>After gate · Test (1,419) · 929 MATCH / 448 LOW_CONFIDENCE / 42 NO_MATCH. Coverage does not establish abstention accuracy.</p>
 <p>WP3 release figures · latency measured on upstream hardware · restricted research cohorts excluded from tables</p>
 <div className="grid md:grid-cols-2 gap-3">{['model_comparison','ablation','latency','no_match'].map(n=><a key={n} href={'/'+n+'.png'} target="_blank" rel="noreferrer"><img src={'/'+n+'.png'} alt={n+' upstream plot, open full size'}/></a>)}</div></div></section>
}