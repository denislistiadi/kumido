import type { InputHTMLAttributes } from "react";

import { cx } from "@/lib/cx";

type InputProps = InputHTMLAttributes<HTMLInputElement>;

export function Input({ className, ...props }: InputProps) {
  return (
    <input
      className={cx(
        "h-9 w-full rounded-md border border-hairline bg-surface px-2.5 text-sm text-ink transition-colors duration-150 ease-out placeholder:text-ink-muted focus:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        className,
      )}
      {...props}
    />
  );
}
