/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#090B0E",
        surface: "#11151B",
        "surface-raised": "#161B22",
        border: "#1F2630",
        "border-strong": "#2D3744",
        foreground: "#E6ECF2",
        muted: "#8B98A9",
        accent: "#38BDF8",
        healthy: "#34D399",
        warning: "#F59E0B",
        danger: "#F87171",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};
