import { AuthGuard } from "@/app/AuthGuard";
import { BoardShell } from "@/app/BoardShell";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

export function App() {
  return (
    <TooltipProvider delayDuration={250}>
      <AuthGuard>
        <BoardShell />
      </AuthGuard>
      <Toaster />
    </TooltipProvider>
  );
}
