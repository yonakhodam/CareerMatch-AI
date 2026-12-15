import Link from 'next/link';
import { ArrowRight, BarChart3, FileText, Lock, Sparkles, Zap, ClipboardCheck } from 'lucide-react';
import {en,DictKey} from './en'
import {fa} from './fa'
export function Home({rtl,start}:{rtl:boolean,start:()=>void}){
 const t=(k:DictKey)=>(rtl?fa:en)[k]
 const alt=(a:string,b:string)=>rtl?b:a
  const steps = [
    { Icon: FileText, t: t('home.s1.t'), d: alt('PDF, DOCX, TXT or manual text.','فایل یا متن رزومه را وارد کن.') },
    { Icon: ClipboardCheck, t: t('home.s2.t'), d: t('home.s2.d') },
    { Icon: BarChart3, t: alt('Explore matches','بررسی پیشنهادها'), d: alt('Up to five jobs with evidence and skill gaps.','حداکثر پنج شغل با شواهد و تحلیل مهارت‌ها.') },
  ];
  const benefits = [
    { Icon: Sparkles, t: t('home.b1.t'), d: alt('Compare matching evidence across jobs.','شواهد تطبیق را مقایسه کن.') },
    { Icon: Lock, t: t('home.b2.t'), d: alt('Local processing with temporary files.','پردازش محلی با فایل موقت.') },
    { Icon: Zap, t: t('home.b3.t'), d: t('home.b3.d') },
  ];
  return (
    <div className="space-y-20">
      <section className="relative overflow-hidden rounded-3xl border border-line bg-surface px-6 py-16 text-center shadow-card sm:px-12 sm:py-24">
        <div aria-hidden className="pointer-events-none absolute -top-24 start-1/2 h-64 w-[36rem] -translate-x-1/2 rounded-full bg-ai/10 blur-3xl rtl:translate-x-1/2 dark:bg-ai/20" />
        <div className="relative mx-auto max-w-3xl">
          <span className="badge-ai"><Sparkles size={14} /> {t('home.badge')}</span>
          <h1 className="mt-6 text-3xl font-extrabold leading-tight sm:text-5xl">{alt('Explore jobs through your skills','با مهارت‌هایت مسیر شغلی پیدا کن')}</h1>
          <p className="mx-auto mt-5 max-w-2xl text-base text-muted sm:text-lg">{alt('Compare your resume with 1,167 historical job descriptions. See the evidence behind each match.','رزومه‌ات را با ۱٬۱۶۷ شرح شغل تاریخی مقایسه کن و دلیل هر پیشنهاد را ببین.')}</p>
          <button onClick={start} className="btn-primary mt-8 !px-7 !py-3 text-base">
            {t('home.cta')} <ArrowRight size={18} className="rtl:rotate-180" />
          </button>
        </div>
      </section>

      <section>
        <h2 className="mb-8 text-center text-2xl font-bold">{t('home.how')}</h2>
        <div className="grid gap-5 sm:grid-cols-3">
          {steps.map(({ Icon, t: title, d }, i) => (
            <div key={i} className="card p-6">
              <span className="grid h-11 w-11 place-items-center rounded-xl bg-mint text-brand2"><Icon size={22} /></span>
              <p className="mt-4 font-semibold">{i + 1}. {title}</p>
              <p className="mt-1.5 text-sm text-muted">{d}</p>
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2 className="mb-8 text-center text-2xl font-bold">{t('home.why')}</h2>
        <div className="grid gap-5 sm:grid-cols-3">
          {benefits.map(({ Icon, t: title, d }, i) => (
            <div key={i} className="card p-6">
              <Icon className="text-brand2" size={24} />
              <p className="mt-4 font-semibold">{title}</p>
              <p className="mt-1.5 text-sm text-muted">{d}</p>
            </div>
          ))}
        </div>
      </section>


    </div>
  );
}
