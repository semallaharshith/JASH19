/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          50: '#F1F5F9',
          100: '#E2E8F0',
          600: '#334155',
          700: '#1E293B',
          800: '#16213A',
          900: '#0F172A',
        },
        teal: {
          50: '#F0FDF9',
          100: '#CCFBF1',
          500: '#14B8A6',
          600: '#0D9488',
          700: '#0F766E',
        },
        surface: '#F8FAFC',
        line: '#E2E8F0',
        muted: '#64748B',
      },
      fontFamily: {
        sans: [
          'Inter',
          '"Plus Jakarta Sans"',
          '"Noto Sans Devanagari"',
          '"Noto Sans Bengali"',
          '"Noto Sans Telugu"',
          'system-ui',
          'sans-serif',
        ],
        display: [
          '"Plus Jakarta Sans"',
          'Inter',
          '"Noto Sans Devanagari"',
          '"Noto Sans Bengali"',
          '"Noto Sans Telugu"',
          'sans-serif',
        ],
      },
      boxShadow: {
        card: '0 1px 2px rgba(15,23,42,0.04), 0 4px 16px rgba(15,23,42,0.05)',
        lift: '0 2px 4px rgba(15,23,42,0.05), 0 12px 32px rgba(15,23,42,0.10)',
      },
    },
  },
  plugins: [],
};
