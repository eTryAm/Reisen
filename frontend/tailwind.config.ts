import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Reisen brand palette
        brand: {
          50:  "#fff7ed",
          100: "#ffedd5",
          200: "#fed7aa",
          300: "#fdba74",
          400: "#fb923c",
          500: "#f97316",   // primary orange
          600: "#ea6c08",   // darker orange
          700: "#c2550c",
          800: "#9a3a0a",
          900: "#7c2d12",
        },
        surface: {
          primary:   "#ffffff",
          secondary: "#f8fafc",
          tertiary:  "#f1f5f9",
          border:    "#e2e8f0",
        },
        text: {
          primary:   "#0f172a",
          secondary: "#475569",
          muted:     "#94a3b8",
          inverse:   "#ffffff",
        },
        status: {
          success: "#16a34a",
          warning: "#d97706",
          error:   "#dc2626",
          info:    "#2563eb",
        },
        captain: {
          online:  "#16a34a",
          offline: "#6b7280",
          busy:    "#d97706",
        },
        ride: {
          requested: "#6b7280",
          searching: "#2563eb",
          assigned:  "#7c3aed",
          arriving:  "#d97706",
          inProgress:"#16a34a",
          completed: "#0f172a",
          cancelled: "#dc2626",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      borderRadius: {
        "4xl": "2rem",
      },
      boxShadow: {
        card:  "0 1px 3px rgba(0,0,0,0.08), 0 1px 2px rgba(0,0,0,0.06)",
        hover: "0 4px 12px rgba(0,0,0,0.12)",
        modal: "0 20px 60px rgba(0,0,0,0.15)",
      },
      animation: {
        "fade-in": "fadeIn 0.2s ease-in-out",
        "slide-up": "slideUp 0.3s ease-out",
        "pulse-soft": "pulseSoft 2s ease-in-out infinite",
      },
      keyframes: {
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        slideUp: {
          "0%": { transform: "translateY(10px)", opacity: "0" },
          "100%": { transform: "translateY(0)", opacity: "1" },
        },
        pulseSoft: {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.6" },
        },
      },
    },
  },
  plugins: [],
};

export default config;
