/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: '#1B2A4A',
          light: '#243557',
          dark: '#111c30',
        },
        gold: {
          DEFAULT: '#C9A84C',
          light: '#d4b96a',
          dark: '#a8873c',
        },
      },
      fontFamily: {
        display: ['Playfair Display', 'Georgia', 'serif'],
        body: ['DM Sans', 'Inter', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
