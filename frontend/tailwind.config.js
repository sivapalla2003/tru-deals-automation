/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          50: "#eef2f8",
          100: "#d5dfef",
          200: "#aec0df",
          300: "#7f9cc9",
          400: "#5074ae",
          500: "#31548e",
          600: "#244171",
          700: "#1b3156",
          800: "#12223d",
          900: "#0b1629",
          950: "#070e1c",
        },
        emerald: {
          50: "#ecfdf5",
          100: "#d1fae5",
          200: "#a7f3d0",
          300: "#6ee7b7",
          400: "#34d399",
          500: "#10b981",
          600: "#059669",
          700: "#047857",
          800: "#065f46",
          900: "#064e3b",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "Noto Sans Telugu",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};
