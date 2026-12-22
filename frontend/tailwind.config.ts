import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          '"Inter"',
          '"DM Sans"',
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          '"Helvetica Neue"',
          "Arial",
          "sans-serif",
        ],
        serif: ['"Fraunces"', "Georgia", "serif"],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
      colors: {
        ink: "#20292e",
        muted: "#56636b",
        paper: "#ffffff",
        stone: "#f7f7f5",
        soft: "#f5f6f5",
        line: "#dce1e3",
        primary: {
          50: "#f2f5f6",
          100: "#e4ebee",
          200: "#c5d3d9",
          300: "#99afb9",
          400: "#688695",
          500: "#385b70",
          600: "#304f61",
          700: "#294453",
          800: "#223946",
          900: "#1a2d37",
          950: "#101f27",
        },
      },
    },
  },
  plugins: [],
};

export default config;
