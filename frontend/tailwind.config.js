/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        body: 'var(--color-body)',
        card: 'var(--color-card)',
        sidebar: 'var(--color-sidebar)',
        border: 'var(--color-border)',
        input: 'var(--color-input)',
        accent: 'rgb(var(--color-accent) / <alpha-value>)',
        'accent-hover': 'rgb(var(--color-accent-hover) / <alpha-value>)',
        'text-primary': 'var(--color-text-primary)',
        'text-secondary': 'var(--color-text-secondary)',
        'text-muted': 'var(--color-text-muted)',
        'sev-critical': 'rgb(var(--color-sev-critical) / <alpha-value>)',
        'sev-high': 'rgb(var(--color-sev-high) / <alpha-value>)',
        'sev-medium': 'rgb(var(--color-sev-medium) / <alpha-value>)',
        'sev-low': 'rgb(var(--color-sev-low) / <alpha-value>)',
        'sev-info': 'rgb(var(--color-sev-info) / <alpha-value>)',
        'row-alt': 'var(--color-row-alt)',
        'sidebar-text': 'var(--color-sidebar-text)',
        'sidebar-text-muted': 'var(--color-sidebar-text-muted)',
        'sidebar-border': 'var(--color-sidebar-border)',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        card: 'var(--shadow-card)',
        'card-hover': 'var(--shadow-card-hover)',
        sidebar: 'var(--shadow-sidebar)',
      },
      fontSize: {
        '2xs': '0.6875rem',
      },
    },
  },
  plugins: [],
};
