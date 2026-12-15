import Link from 'next/link';
import { Sparkles } from 'lucide-react';

export function Logo({ name, logoUrl, href = '/' }: { name: string; logoUrl: string | null; href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2.5 font-bold">
      {logoUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={logoUrl} alt="" className="h-8 w-8 rounded-lg object-contain" />
      ) : (
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand text-onbrand">
          <Sparkles size={18} />
        </span>
      )}
      <span className="max-w-[12rem] truncate text-base sm:max-w-xs">{name}</span>
    </Link>
  );
}
