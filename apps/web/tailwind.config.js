import defaultTheme from 'tailwindcss/defaultTheme'

// As cores vêm das variáveis CSS em src/styles/tokens.css (canais RGB), assim
// o tema inteiro muda num lugar só e o Tailwind ainda aceita opacidade (bg-brand/10).
const token = (name) => `rgb(var(--color-${name}) / <alpha-value>)`

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  // Modo escuro preparado (tokens prontos), mas desligado: nada define data-theme="dark".
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        bg: token('bg'),
        surface: { DEFAULT: token('surface'), muted: token('surface-muted') },
        border: { DEFAULT: token('border'), strong: token('border-strong') },
        fg: token('fg'),
        muted: token('muted'),
        subtle: token('subtle'),
        brand: {
          DEFAULT: token('brand'),
          hover: token('brand-hover'),
          soft: token('brand-soft'),
          fg: token('brand-fg'),
        },
        success: {
          DEFAULT: token('success'),
          soft: token('success-soft'),
          fg: token('success-fg'),
        },
        warning: {
          DEFAULT: token('warning'),
          soft: token('warning-soft'),
          fg: token('warning-fg'),
        },
        danger: { DEFAULT: token('danger'), soft: token('danger-soft'), fg: token('danger-fg') },
        info: { DEFAULT: token('info'), soft: token('info-soft'), fg: token('info-fg') },
        series: { 1: token('series-1'), 2: token('series-2') },
      },
      fontFamily: {
        sans: ['"Inter Variable"', 'Inter', ...defaultTheme.fontFamily.sans],
      },
      borderRadius: {
        sm: 'var(--radius-sm)',
        md: 'var(--radius-md)',
        lg: 'var(--radius-lg)',
        xl: 'var(--radius-xl)',
      },
      boxShadow: {
        popover: 'var(--shadow-popover)',
        card: 'var(--shadow-card)',
      },
      transitionDuration: {
        fast: 'var(--duration-fast)',
        base: 'var(--duration-base)',
      },
      letterSpacing: {
        tightish: '-0.011em',
        display: '-0.022em',
      },
      spacing: {
        sidebar: 'var(--sidebar-width)',
        'sidebar-collapsed': 'var(--sidebar-width-collapsed)',
      },
    },
  },
  plugins: [],
}
