/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(var(--border) / <alpha-value>)",
        input: "hsl(var(--input) / <alpha-value>)",
        ring: "hsl(var(--ring) / <alpha-value>)",
        background: "hsl(var(--background) / <alpha-value>)",
        foreground: "hsl(var(--foreground) / <alpha-value>)",
        primary: {
          DEFAULT: "hsl(var(--primary) / <alpha-value>)",
          foreground: "hsl(var(--primary-foreground) / <alpha-value>)",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary) / <alpha-value>)",
          foreground: "hsl(var(--secondary-foreground) / <alpha-value>)",
        },
        muted: {
          DEFAULT: "hsl(var(--muted) / <alpha-value>)",
          foreground: "hsl(var(--muted-foreground) / <alpha-value>)",
        },
        accent: {
          DEFAULT: "hsl(var(--accent) / <alpha-value>)",
          foreground: "hsl(var(--accent-foreground) / <alpha-value>)",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive) / <alpha-value>)",
          foreground: "hsl(var(--destructive-foreground) / <alpha-value>)",
        },
        card: {
          DEFAULT: "hsl(var(--card) / <alpha-value>)",
          foreground: "hsl(var(--card-foreground) / <alpha-value>)",
        },
        encre: "#111111",
        papier: "#F7F4EB",
        bleu: "#1D4ED8",
        jaune: "#FACC15",
        rouge: "#DC2626",
        vert: "#16A34A",
        line: "var(--line)",
      },
      fontFamily: {
        display: [
          '"Bricolage Grotesque"',
          "Impact",
          '"Arial Narrow"',
          '"Segoe UI"',
          "sans-serif",
        ],
        mono: ['"Space Mono"', "Consolas", '"Courier New"', "monospace"],
      },
      boxShadow: {
        hard: "3px 3px 0 var(--hard-shadow)",
        "hard-sm": "2px 2px 0 var(--hard-shadow)",
        "hard-lg": "4px 4px 0 var(--hard-shadow)",
        "hard-blue": "3px 3px 0 #1D4ED8",
        "hard-jaune": "3px 3px 0 #FACC15",
      },
      borderRadius: {
        lg: "0.5rem",
        xl: "0.625rem",
      },
      keyframes: {
        "fade-in": {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        "fade-in": "fade-in 0.18s ease-out",
      },
    },
  },
  plugins: [],
};
