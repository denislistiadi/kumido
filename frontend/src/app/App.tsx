import { AuthGuard } from "@/app/AuthGuard";
import { BoardShell } from "@/app/BoardShell";

export function App() {
  return (
    <AuthGuard>
      <BoardShell />
    </AuthGuard>
  );
}
