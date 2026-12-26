/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        navy: { 700: '#16244f', 800: '#0f1a3d', 900: '#0a1128' },
      },
    },
  },
  plugins: [],
};
