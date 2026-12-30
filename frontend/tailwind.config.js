// Colour values live in src/styles.css as design tokens.
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: token("ink"),
        canvas: token("canvas"),
        tint: token("tint"),
        line: token("line"),
        navy: { DEFAULT: token("navy"), dark: token("navy-dark"), light: token("navy-light") },
        brand: { DEFAULT: token("brand"), dark: token("brand-dark"), bright: token("brand-bright"), soft: token("brand-soft") },
        accent: { DEFAULT: token("accent"), soft: token("accent-soft") },
        success: { DEFAULT: token("success"), soft: token("success-soft") },
        warning: { DEFAULT: token("warning"), soft: token("warning-soft") },
        danger: { DEFAULT: token("danger"), soft: token("danger-soft") },
        info: { DEFAULT: token("info"), soft: token("info-soft") },
        // Slightly darker than Tailwind's default so small text stays readable on tints.
        slate: { 500: "#55637a" },
      },
      boxShadow: {
        card: "0 1px 2px rgb(16 34 66 / 6%), 0 4px 14px rgb(16 34 66 / 6%)",
        raised: "0 10px 28px rgb(16 34 66 / 13%)",
      },
    },
  },
  plugins: [],
};
