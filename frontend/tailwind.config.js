/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: "#0B1210",
        surface: "#131B18",
        primary: "#1E7A4C",
        accent: "#4CC38A", // green text and icons: primary is too dark to read on these backgrounds
        secondary: "#C9A227",
        positive: "#2ECC71",
        negative: "#E74C3C",
        neutralText: "#E6EDEA",
        mutedText: "#8FA096",
        border: "#34463D", // light enough to be seen on cards
      },
      fontFamily: {
        sans: ["var(--font-text)", "system-ui", "sans-serif"],
        heading: ["var(--font-text)", "system-ui", "sans-serif"],
      },
      // One step larger than Tailwind's own, because these pages are mostly small text and figures.
      fontSize: {
        "2xs": ["0.75rem", "1rem"],
        xs: ["0.8125rem", "1.25rem"],
        sm: ["0.9375rem", "1.45rem"],
        base: ["1rem", "1.6rem"],
      },
      borderRadius: {
        card: "12px",
      },
    },
  },
  plugins: [],
};
