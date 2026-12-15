import {z} from 'zod'
import {useState} from 'react'
import {ScoreRing} from './ScoreRing'
const numbers=z.record(z.number().nullable())
const list=z.array(z.string())
export const response=z.object({
 status:z.enum(['MATCH','LOW_CONFIDENCE','NO_MATCH','INSUFFICIENT_INFORMATION']),
 input_warnings:list,n_returned:z.number(),n_jobs_scored:z.number(),configuration_id:z.string(),descriptions:z.record(z.string()),
 recommendations:z.array(z.object({job_id:z.string(),rank:z.number(),job_title:z.string(),category:z.string(),hybrid_score:z.number(),matched_skills:list,
 skill_gap:z.object({matched_required_skills:list,missing_required_skills:list,matched_preferred_skills:list,missing_preferred_skills:list}).passthrough(),
 raw_components:numbers,normalized_components:numbers,effective_weights:numbers,component_contributions:numbers,improvement_suggestions:list,warnings:list}).passthrough())
}).passthrough()
export type Data=z.infer<typeof response>
export function Evidence({value}:{value:unknown}){
 return <pre dir="ltr" className="bg-bg p-3 rounded-xl max-h-80 overflow-auto" tabIndex={0}>{JSON.stringify(value,null,2)}</pre>
}
export function Results({data,fa}:{data:Data,fa:boolean}){
 const [q,set]=useState('')
 const t=(a:string,b:string)=>fa?b:a
 const visible=data.recommendations.filter(j=>[j.job_id,j.job_title,j.category].join(' ').toLowerCase().includes(q.trim().toLowerCase()))
 return <section className="space-y-4">
 <h1 className="font-bold text-2xl" dir="ltr">{data.status} · {data.n_returned} / {data.n_jobs_scored}</h1>
 <p>{t('Historical roles only. Scores describe matching evidence, not hiring probabilities. Unobserved skills remain unknown.','این شغل‌ها تاریخی‌اند. امتیاز، شواهد تطبیق است و احتمال استخدام نیست. مهارت مشاهده‌نشده نامشخص است.')}</p>
 {data.input_warnings.map(x=><p key={x}>{t(x,'متن بسیار کوتاه است. شواهد محدودند.')}</p>)}
 {data.status==='LOW_CONFIDENCE'&&<strong>{t('Caution — fewer than five jobs passed the evidence gate.','احتیاط، کمتر از پنج شغل از آستانهٔ شواهد عبور کردند.')}</strong>}
 {!data.n_returned?<p className="card p-6">{data.status==='NO_MATCH'?t('No job passed the gate. Try adding relevant project evidence.','هیچ شغلی از آستانه عبور نکرد. شواهد پروژه‌های مرتبط را اضافه کنید.'):t('Insufficient skill information. Add a Skills section.','اطلاعات کافی نیست. بخش Skills اضافه کنید.')}</p>:<>
 <label className="block">{t('Filter returned jobs by title, category or ID','جست‌وجو در نتایج با عنوان، دسته یا شناسه')}<input className="input mt-2" value={q} onChange={e=>set(e.target.value)}/></label>
 {!visible.length&&<p>{t('Clear the filter to see all results.','فیلتر را پاک کنید.')}</p>}</>}
 {visible.map(j=><article key={j.job_id} data-id={j.job_id} data-score={j.hybrid_score} className="card p-5 space-y-3">
 <div className="flex items-center justify-between gap-2" dir="ltr"><div><p className="text-sm text-muted">{j.category} · {j.job_id}</p><h2 className="text-xl font-bold">#{j.rank} {j.job_title}</h2></div><ScoreRing value={j.hybrid_score} label="Evidence"/></div>
 <p dir="auto" className="line-clamp-2 text-muted">{data.descriptions[j.job_id]}</p>
 <p className="rounded-xl bg-mint p-3">{t('Observed','مشاهده شده')} · <bdi>{j.matched_skills.join(', ')||'—'}</bdi></p>
 <details><summary>{t('Job details','شرح شغل')}</summary><pre dir="auto" className="max-h-60 overflow-auto" tabIndex={0}>{data.descriptions[j.job_id]}</pre></details>
 <details><summary>{t('Skill gap & ranking evidence','تحلیل مهارت و دلیل رتبه')}</summary>
 {Object.entries(j.skill_gap).slice(0,4).map(([k,v],i)=><p key={k}>{[t('Required · observed','ضروری · دیده شده'),t('Required · unobserved','ضروری · دیده نشده'),t('Preferred · observed','ترجیحی · دیده شده'),t('Preferred · unobserved','ترجیحی · دیده نشده')][i]} — <bdi>{(v as string[]).join(', ')||'—'}</bdi></p>)}
 <p className="my-3">{t('Compare the sums of contributions. Train percentiles, 90% TF-IDF and 10% skills, adjusted for unavailable signals. Qualifications are descriptive.','جمع سهم‌ها را مقایسه کنید. صدک آموزش، ۹۰٪ بازیابی متنی و ۱۰٪ مهارت با تعدیل برای مؤلفه‌های ناموجود. مدارک و سابقه صرفاً توصیفی هستند.')}</p>
 <div dir="ltr" className="overflow-auto" tabIndex={0}><table className="text-sm"><thead><tr>{['Component','Raw','Normalized','Weight','Contribution'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>
 {Object.keys(j.raw_components).map(k=><tr key={k}><th>{k==='semantic'?'TF-IDF':k}</th>{[j.raw_components,j.normalized_components,j.effective_weights,j.component_contributions].map((o,i)=><td key={i}>{o[k]?.toFixed(6)??'—'}</td>)}</tr>)}
 </tbody></table><strong>Σ {j.hybrid_score}</strong>
 {[...j.improvement_suggestions,...j.warnings].map(v=><p className="my-2" key={v}>{v}</p>)}</div>
 <details><summary>{t('Qualifications & full evidence','مدارک، سابقه و جزئیات')}</summary><Evidence value={j}/></details></details></article>)}
 <small>WP3 · {data.configuration_id}</small></section>
}