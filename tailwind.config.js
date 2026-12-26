/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: { 700: '#1b2742', 800: '#0d1528', 900: '#080e1c' },
      },
    },
  },
  plugins: [],
};
