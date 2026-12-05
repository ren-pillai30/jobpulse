export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Plus Jakarta Sans", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      colors: {
        obsidian: "#09090b",
        surface: "#111114",
        line: "#27272a",
      },
      boxShadow: {
        glow: "0 0 24px rgba(16, 185, 129, 0.12)",
      },
    },
  },
  plugins: [],
};
