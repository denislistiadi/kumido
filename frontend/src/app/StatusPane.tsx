import { Loader2 } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

export function LoadingPane({ label }: { label: string }) {
  return (
    <div className="flex h-full items-center justify-center px-4">
      <p className="flex items-center gap-2 text-xs text-ink-muted">
        <Loader2 size={14} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
        {label}
      </p>
    </div>
  );
}

interface ErrorPaneProps {
  message: string;
  onRetry: () => void;
}

export function ErrorPane({ message, onRetry }: ErrorPaneProps) {
  return (
    <div className="flex h-full items-center justify-center px-4">
      <div className="w-full max-w-sm space-y-3">
        <Alert>{message}</Alert>
        <Button size="sm" variant="secondary" onClick={onRetry}>
          Retry
        </Button>
      </div>
    </div>
  );
}
