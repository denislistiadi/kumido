import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { LoginView } from "@/features/auth/LoginView";
import { useAuth } from "@/features/auth/useAuth";
import { errorMessage } from "@/lib/apiClient";

export function AuthGuard({ children }: { children: ReactNode }) {
  const auth = useAuth();

  if (auth.isPending) {
    return (
      <main className="flex min-h-full items-center justify-center bg-canvas">
        <p className="flex items-center gap-2 text-xs text-ink-muted">
          <Loader2 size={14} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
          Loading session
        </p>
      </main>
    );
  }

  if (auth.isError) {
    return (
      <main className="flex min-h-full items-center justify-center bg-canvas px-4">
        <div className="w-full max-w-[360px] space-y-3">
          <Alert>{errorMessage(auth.error)}</Alert>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              void auth.refetch();
            }}
          >
            Retry
          </Button>
        </div>
      </main>
    );
  }

  if (auth.data === null) {
    return <LoginView />;
  }

  return <>{children}</>;
}
