'use client'
import {useState,useEffect} from 'react'
import {z} from 'zod'
import {Home} from '../components/Home'
import {Logo} from '../components/Logo'
import {Results,response,Data,Evidence} from '../components/Results'
import {Performance} from '../components/Performance'
const schema=z.object({resume_text:z.string(),processed_text:z.string(),skills:z.array(z.string()),education_level:z.string().nullable(),years_experience:z.number().nullable(),warnings:z.array(z.string())}).passthrough()
export default function App(){
 const [fa,F]=useState(false),[step,S]=useState('home'),[busy,B]=useState(''),[error,E]=useState('')
 const [text,T]=useState(''),[parsed,P]=useState<z.infer<typeof schema>>(),[data,D]=useState<Data>(),[metrics,M]=useState(false)
 const t=(a:string,b:string)=>fa?b:a
 useEffect(()=>{document.documentElement.lang=fa?'fa':'en';document.documentElement.dir=fa?'rtl':'ltr'},[fa])
 useEffect(()=>{document.querySelector('main')?.focus();window.scrollTo(0,0)},[step,metrics])
 const clear=()=>{if(confirm(t('Clear this resume and all results?','رزومه و همهٔ نتایج پاک شوند؟'))){T('');P(undefined);D(undefined);S('input');E('');M(false)}}
 async function send(file?:File,analyze=false){
  E('')
  const ext=file?.name.includes('.')?file.name.split('.').pop()?.toLowerCase():file?'invalid':'txt'
  if(file&&(!['pdf','txt','docx'].includes(ext||'')||!file.size||file.size>4194304)){E(t('Check file size and type.','حجم و نوع فایل را بررسی کنید.'));return}
  B(analyze?'analysis':file?'upload':'parse')
  try{
   if(file)await new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())))
   const body=file?await file.arrayBuffer():analyze?parsed!.processed_text:text
   const pending=fetch(analyze?'/recommend':'/parse/'+ext,{method:'POST',headers:{'X-Local':'1','Content-Type':file?(file.type||'application/octet-stream'):'text/plain'},body,signal:AbortSignal.timeout(35000)})
   if(file)B('parse')
   const r=await pending
   if(!r.ok){E([422,415,413].includes(r.status)?t('Unreadable file or unsupported content. Check limits or paste accessible text.','متن قابل خواندن نیست. محدودیت‌ها را بررسی کنید یا متن را وارد کنید.'):t('Service busy or unavailable. Check /ready and retry.','سرویس مشغول یا در دسترس نیست. دوباره تلاش کنید.')+' '+r.status);return}
   if(analyze){D(response.parse(await r.json()));S('results')}
   else{const p=schema.parse(await r.json());P(p);T(p.resume_text);S('review')}
  }catch{E(t('Cannot get a valid local response. Check run.bat and retry.','پاسخ محلی معتبر دریافت نشد. اجرای برنامه را بررسی کنید.'))}
  finally{B('')}
 }
 return <><header className="bg-surface border-b border-line"><nav className="container-x flex flex-wrap items-center justify-between gap-3 py-4">
 <Logo name="CareerMatch AI" logoUrl={null} href="#top"/>
 <div className="flex flex-wrap gap-3 items-center text-sm font-semibold">
 <button disabled={!!busy} onClick={()=>M(!metrics)}>{metrics?t('Back','بازگشت'):t('Model performance','عملکرد مدل')}</button>
 <button onClick={()=>document.documentElement.classList.toggle('dark')}>{t('Theme','پوسته')}</button>
 <button className="btn-ghost" onClick={()=>F(!fa)}>{fa?'English':'فارسی'}</button>
 {text&&<button disabled={!!busy} className="btn-danger" onClick={clear}>{t('Clear','پاک کردن')}</button>}</div></nav></header>
 <main id="top" tabIndex={-1} className="container-x py-8 outline-none">
 {metrics?<Performance fa={fa}/>:step==='home'?<Home rtl={fa} start={()=>S('input')}/>:<div className="max-w-3xl mx-auto space-y-5">
 <ol className="flex gap-2 text-sm">{['input','review','results'].map((x,i)=><li className={'flex-1 border-b-4 py-2 '+(x===step?'border-brand font-bold':'border-line')} key={x} aria-current={x===step?'step':undefined}>{i+1} · {[t('Resume','رزومه'),t('Review','بازبینی'),t('Matches','نتایج')][i]}</li>)}</ol>
 <p role="status">{busy==='analysis'?t('Analyzing jobs…','تحلیل مشاغل…'):busy==='upload'?t('Reading file…','خواندن فایل…'):busy?t('Processing resume…','پردازش رزومه…'):''}</p>
 {error&&<p role="alert" className="card p-4">{error}</p>}
 <fieldset disabled={!!busy} className="min-w-0 space-y-4">
 {step==='input'?<section className="card p-6 space-y-4">
 <h1 className="text-2xl font-bold">{t('Share your resume','رزومه را وارد کنید')}</h1>
 <p>{t('Processed locally. Omit personal identifiers. English skills work best.','پردازش محلی است. اطلاعات شخصی را حذف کنید. مهارت‌ها را ترجیحاً انگلیسی بنویسید.')}</p>
 <p className="text-sm text-muted">{t('Text PDF up to 30 pages, DOCX or UTF-8 TXT · 4 MiB · 30,000 characters · no OCR','PDF متنی تا ۳۰ صفحه، DOCX یا TXT با UTF-8 · سقف ۴ مگابایت و ۳۰ هزار نویسه · بدون OCR')}</p>
 <label className="block">{t('Upload & review','بارگذاری و بازبینی')}<input className="input mt-2" type="file" accept=".pdf,.docx,.txt" onChange={e=>{const f=e.target.files?.[0];e.target.value='';if(f&&(!text||confirm(t('Replace current text?','متن جایگزین شود؟'))))send(f)}}/></label>
 <label className="block">{t('Or enter text','یا متن را بنویسید')}<textarea className="input mt-2" rows={6} dir="auto" placeholder="Skills: Python, SQL, Docker, PostgreSQL" value={text} onChange={e=>T(e.target.value)}/></label>
 <p>{text.length} / 30000</p><button className="btn-primary" disabled={!text.trim()||text.length>30000} onClick={()=>send()}>{t('Review','بازبینی')}</button></section>
 :step==='review'&&parsed?<section className="card p-6 space-y-4">
 <h1 className="font-bold text-2xl">{t('Review unverified claims','بازبینی ادعاهای تأییدنشده')}</h1>
 <p>{t('Skills','مهارت‌ها')} · {parsed.skills.join(', ')||'—'}</p>
 <p>{t('Education','تحصیلات')} · {parsed.education_level??'—'} / {t('Years of experience','سال تجربه')} · {parsed.years_experience??'—'}</p>
 <p>{t('— means unknown','— یعنی نامشخص')}</p>
 {parsed.warnings.map(x=><p key={x}>{x}</p>)}
 <pre dir="auto" className="bg-bg p-4 max-h-60 overflow-auto" tabIndex={0}>{parsed.processed_text}</pre>
 <details><summary>{t('Original & parser evidence','متن اصلی و شواهد استخراج')}</summary><Evidence value={parsed}/></details>
 <button className="btn-primary" onClick={()=>send(undefined,true)}>{t('Analyze','تحلیل')}</button></section>
 :data&&<Results fa={fa} data={data}/>}
 {step!=='input'&&<button className="btn-ghost" onClick={()=>{E('');D(undefined);P(undefined);S('input')}}>{t('Edit resume','ویرایش رزومه')}</button>}
 </fieldset></div>}</main>
 <footer className="container-x py-6 text-muted text-sm">iWISE 14 · Delsa / Youna / Sana / Sina · {t('Local career exploration','کاوش شغلی محلی')}</footer></>
}