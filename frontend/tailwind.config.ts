import type { Config } from 'tailwindcss';

const c = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: 'class',
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: c('bg'),
        surface: c('surface'),
        surface2: c('surface2'),
        line: c('line'),
        fg: c('fg'),
        muted: c('muted'),
        brand: c('brand'),
        brand2: c('brand2'),
        mint: c('mint'),
        onbrand: c('onbrand'),
        ai: c('ai'),
      },
      boxShadow: {
        card: '0 1px 2px rgb(var(--shadow) / 0.06), 0 4px 16px rgb(var(--shadow) / 0.06)',
        glow: '0 0 0 1px rgb(var(--ai) / 0.35), 0 0 24px rgb(var(--ai) / var(--glow))',
      },
    },
  },
  plugins: [],
};
export default config;
