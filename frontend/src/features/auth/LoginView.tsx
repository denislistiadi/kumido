import { useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { errorMessage } from "@/lib/apiClient";
import { useLogin } from "@/features/auth/useAuth";

export function LoginView() {
  const login = useLogin();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    login.mutate(
      { email: email.trim(), password },
      { onError: (mutationError) => setError(errorMessage(mutationError)) },
    );
  }

  const canSubmit = email.trim().length > 0 && password.length > 0 && !login.isPending;

  return (
    <main className="flex min-h-full items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[360px]">
        <div className="mb-5">
          <p className="text-[15px] font-semibold tracking-[-0.015em] text-ink">Kumido</p>
          <p className="mt-1 text-xs text-ink-muted">Operations board sign-in</p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-lg border border-hairline bg-surface p-5"
        >
          <h1 className="text-lg font-semibold tracking-[-0.015em] text-ink">Sign in</h1>

          {error ? <Alert>{error}</Alert> : null}

          <Field label="Email" htmlFor="login-email">
            <Input
              id="login-email"
              name="email"
              type="email"
              autoComplete="username"
              autoFocus
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>

          <Field label="Password" htmlFor="login-password">
            <Input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>

          <Button type="submit" className="w-full" disabled={!canSubmit}>
            {login.isPending ? "Signing in" : "Sign in"}
          </Button>
        </form>
      </div>
    </main>
  );
}
