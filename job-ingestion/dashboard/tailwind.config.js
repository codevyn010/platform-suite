/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        green: {
          primary: '#28A745',
          light:   '#d4edda',
          hover:   '#218838',
        },
        surface: {
          bg:     '#F5F5F4',
          card:   '#FFFFFF',
          border: '#d6d6d6',
        },
        text: {
          dark: '#2c2c2c',
          muted: '#6c757d',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Arial', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
