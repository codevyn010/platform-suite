/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Brand Design System Colors
        'brand-green': '#00FF91',
        'brand-gray': '#F8F5F0',
        'soft-green': '#E4F8E2',
        'green-2': '#26B87D',
        'green-3': '#247066',
        'oxford-blue': '#002147',
        'light-green': '#D7FFEF',
        'border-light': '#E5E7EB',
        'text-muted': '#6B7280',
        'warning': '#F59E0B',
        'error': '#EF4444',
        'info-blue': '#3B82F6',
      },
      fontFamily: {
        sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      transitionDuration: {
        'fast': '150ms',
        'normal': '200ms',
        'slow': '300ms',
      },
    },
  },
  plugins: [],
}
