/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,ts,jsx,tsx,mdx}", "./lib/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        flash: {
          bg: "#0a0a0f",
          surface: "#12121a",
          border: "#1e1e2e",
          accent: "#6366f1",
          "accent-bright": "#818cf8",
          success: "#22c55e",
          error: "#ef4444",
          warning: "#f59e0b",
          text: "#e2e8f0",
          muted: "#64748b",
        },
      },
      animation: {
        "pulse-glow": "pulse-glow 2s ease-in-out infinite",
        "spin-slow": "spin 3s linear infinite",
      },
      keyframes: {
        "pulse-glow": {
          "0%, 100%": {
            boxShadow: "0 0 5px rgba(99, 102, 241, 0.3)",
          },
          "50%": {
            boxShadow: "0 0 20px rgba(99, 102, 241, 0.6)",
          },
        },
      },
    },
  },
  plugins: [],
};
