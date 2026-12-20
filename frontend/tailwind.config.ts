import type { Config } from "tailwindcss";
import animate from "tailwindcss-animate";

const config = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        card: {
          DEFAULT: "var(--card)",
          foreground: "var(--card-foreground)",
        },
        popover: {
          DEFAULT: "var(--popover)",
          foreground: "var(--popover-foreground)",
        },
        primary: {
          DEFAULT: "var(--primary)",
          foreground: "var(--primary-foreground)",
        },
        secondary: {
          DEFAULT: "var(--secondary)",
          foreground: "var(--secondary-foreground)",
        },
        muted: {
          DEFAULT: "var(--muted)",
          foreground: "var(--muted-foreground)",
        },
        accent: {
          DEFAULT: "var(--accent)",
          foreground: "var(--accent-foreground)",
        },
        destructive: {
          DEFAULT: "var(--destructive)",
          foreground: "var(--destructive-foreground)",
        },
        border: "var(--border)",
        input: "var(--input)",
        ring: "var(--ring)",
        overlay: "var(--overlay)",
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
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans Variable"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', "ui-monospace", "monospace"],
      },
      boxShadow: {
        quiet: "0 1px 2px rgba(26, 25, 22, 0.06)",
        drag: "0 2px 6px rgba(26, 25, 22, 0.10)",
        drawer: "-8px 0 24px rgba(26, 25, 22, 0.10)",
      },
      keyframes: {
        "pulse-soft": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
        "caret-blink": {
          "0%,70%,100%": { opacity: "1" },
          "20%,50%": { opacity: "0" },
        },
      },
      animation: {
        "pulse-soft": "pulse-soft 1.8s ease-in-out infinite",
        "caret-blink": "caret-blink 1.25s ease-out infinite",
      },
    },
  },
  plugins: [animate],
} satisfies Config;

export default config;
