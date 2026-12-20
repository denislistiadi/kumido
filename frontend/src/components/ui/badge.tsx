import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-xs font-medium leading-none",
  {
    variants: {
      variant: {
        running: "border-transparent bg-status-running-bg text-status-running-fg",
        blocked: "border-transparent bg-status-fail-bg text-status-fail-fg",
        ready: "border-transparent bg-status-pass-bg text-status-pass-fg",
        review: "border-transparent bg-status-running-bg text-status-running-fg",
        neutral: "border-transparent bg-status-idle-bg text-status-idle-fg",
        outline: "border-border bg-transparent text-ink-secondary",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, children, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props}>
      {variant === "running" ? (
        <span
          className="h-1.5 w-1.5 rounded-full bg-status-running-fg motion-safe:animate-pulse-soft"
          aria-hidden="true"
        />
      ) : null}
      {children}
    </span>
  );
}

export { Badge, badgeVariants };
