import type { TextareaHTMLAttributes } from "react";

import { cx } from "@/lib/cx";

type TextareaProps = TextareaHTMLAttributes<HTMLTextAreaElement>;

export function Textarea({ className, ...props }: TextareaProps) {
  return (
    <textarea
      className={cx(
        "min-h-[88px] w-full resize-y rounded-md border border-hairline bg-surface px-2.5 py-2 text-sm text-ink transition-colors duration-150 ease-out placeholder:text-ink-muted focus:border-accent focus:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        className,
      )}
      {...props}
    />
  );
}
