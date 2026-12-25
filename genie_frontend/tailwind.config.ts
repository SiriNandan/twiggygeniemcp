import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        cream: "rgb(var(--rgb-cream) / <alpha-value>)",
        semolina: "rgb(var(--rgb-semolina) / <alpha-value>)",
        ink: "rgb(var(--rgb-ink) / <alpha-value>)",
        chilli: "rgb(var(--rgb-chilli) / <alpha-value>)",
        turmeric: "rgb(var(--rgb-turmeric) / <alpha-value>)",
        curry: "rgb(var(--rgb-curry) / <alpha-value>)",
      },
      fontFamily: {
        display: ["var(--font-display)", "Fraunces", "Georgia", "Cambria", "serif"],
        sans: [
          "var(--font-sans)",
          "Plus Jakarta Sans",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
      },
      keyframes: {
        "genie-float": {
          "0%, 100%": { transform: "translateY(0px)" },
          "50%": { transform: "translateY(-4px)" },
        },
        "steam-rise": {
          "0%, 100%": { opacity: "0.35", transform: "translateY(2px)" },
          "50%": { opacity: "0.9", transform: "translateY(-3px)" },
        },
      },
      animation: {
        "genie-float": "genie-float 3.2s ease-in-out infinite",
        "steam-rise": "steam-rise 2.4s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
