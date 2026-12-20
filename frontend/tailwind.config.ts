import type { Config } from "tailwindcss";

const config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        column: "var(--bg-column)",
        hover: "var(--bg-hover)",
        hairline: "var(--border-hairline)",
        strong: "var(--border-strong)",
        ink: {
          DEFAULT: "var(--ink-primary)",
          secondary: "var(--ink-secondary)",
          muted: "var(--ink-muted)",
        },
        accent: {
          DEFAULT: "var(--accent-primary)",
          hover: "var(--accent-hover)",
          tint: "var(--accent-tint)",
          ink: "var(--accent-ink)",
        },
        status: {
          running: {
            fg: "var(--status-running-fg)",
            bg: "var(--status-running-bg)",
          },
          pass: {
            fg: "var(--status-pass-fg)",
            bg: "var(--status-pass-bg)",
          },
          fail: {
            fg: "var(--status-fail-fg)",
            bg: "var(--status-fail-bg)",
          },
          idle: {
            fg: "var(--status-idle-fg)",
            bg: "var(--status-idle-bg)",
          },
        },
        term: {
          DEFAULT: "var(--term-bg)",
          surface: "var(--term-surface)",
          border: "var(--term-border)",
          text: "var(--term-text)",
          muted: "var(--term-muted)",
        },
        diff: {
          add: {
            bg: "var(--diff-add-bg)",
            fg: "var(--diff-add-fg)",
          },
          del: {
            bg: "var(--diff-del-bg)",
            fg: "var(--diff-del-fg)",
          },
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans Variable"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', "ui-monospace", "monospace"],
      },
      boxShadow: {
        quiet: "0 1px 2px rgba(26, 25, 22, 0.06)",
        drawer: "-8px 0 24px rgba(26, 25, 22, 0.10)",
      },
      keyframes: {
        "pulse-soft": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
      },
      animation: {
        "pulse-soft": "pulse-soft 1.8s ease-in-out infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;

export default config;
