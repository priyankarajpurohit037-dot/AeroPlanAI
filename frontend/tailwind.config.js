/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: '#04070D',
          900: '#060A13',
          850: '#09101E',
          800: '#0F172A',
          700: '#1E293B',
          600: '#334155',
        },
        telemetry: {
          crimson: '#EF4444',
          amber: '#F59E0B',
          emerald: '#10B981',
          cyan: '#38BDF8',
          slate: '#64748B',
        },
        aeronav: {
          950: '#060A13',
          900: '#09101E',
          850: '#0E1726',
          800: '#141E33',
          700: '#1E2B48',
          600: '#2A3B61',
        },
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', '"IBM Plex Mono"', 'monospace'],
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        glass: 'inset 0 1px 0 rgba(255, 255, 255, 0.08), 0 8px 32px rgba(0, 0, 0, 0.45)',
        'glass-hover': 'inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 12px 40px rgba(0, 0, 0, 0.6)',
        'glow-crimson': '0 0 20px rgba(239, 68, 68, 0.35)',
        'glow-amber': '0 0 20px rgba(245, 158, 11, 0.35)',
        'glow-emerald': '0 0 20px rgba(16, 185, 129, 0.35)',
        'glow-cyan': '0 0 20px rgba(56, 189, 248, 0.35)',
      },
    },
  },
  plugins: [],
};
