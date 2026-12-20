import { X } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

type AlertVariant = "default" | "destructive";

export interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: AlertVariant;
  onDismiss?: () => void;
}

const alertVariants: Record<AlertVariant, string> = {
  default: "bg-column text-ink-secondary",
  destructive: "bg-status-fail-bg text-status-fail-fg",
};

const Alert = React.forwardRef<HTMLDivElement, AlertProps>(
  ({ className, variant = "destructive", onDismiss, children, ...props }, ref) => (
    <div
      ref={ref}
      role="alert"
      className={cn(
        "flex items-start gap-2 rounded-md border border-border px-3 py-2 text-xs leading-relaxed",
        alertVariants[variant],
        className,
      )}
      {...props}
    >
      <div className="min-w-0 flex-1">{children}</div>
      {onDismiss ? (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss message"
          className="mt-px rounded p-0.5 text-current transition-colors duration-150 ease-out hover:bg-hover focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
        >
          <X size={14} strokeWidth={1.75} aria-hidden="true" />
        </button>
      ) : null}
    </div>
  ),
);
Alert.displayName = "Alert";

export { Alert };
