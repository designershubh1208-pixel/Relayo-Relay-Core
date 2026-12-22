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
        neutral: {
          50: "#f5f5f5",
          100: "#f0f0f0",
          200: "#dbdbdb",
          300: "#c2c2c2",
          400: "#9e9e9e",
          500: "#808080",
          600: "#6b6b6b",
          700: "#575757",
          800: "#424242",
          900: "#333333",
          950: "#212121",
        },
        accent: "#688695",
        accentLight: "#c5d3d9",
        gradientBlue: "#385b70",
        deepBg: "#05050f",
        surfaceDark: "#111111",
        lightBg: "#f3f3f3",
      },
    },
  },
  plugins: [],
};

export default config;
