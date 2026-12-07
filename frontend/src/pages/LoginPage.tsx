import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import { BrandMark } from "../components/ui/Icons";
import { useAuth } from "../context/AuthContext";
import { ApiClientError, apiClient } from "../services/apiClient";
import type { AuthProvidersResponse } from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

type AuthTab = "signin" | "register";

export function LoginPage() {
  const { setToken } = useAuth();
  const navigate = useNavigate();
  const [providers, setProviders] = useState<AuthProvidersResponse | null>(null);
  const [tab, setTab] = useState<AuthTab>("signin");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getAuthProviders()
      .then(setProviders)
      .catch(() => setError("Could not connect to the Recall backend."));
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res =
        tab === "register"
          ? await apiClient.register(email.trim(), name.trim(), password)
          : await apiClient.login(email.trim(), password);
      setToken(res.access_token);
      navigate("/", { replace: true });
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Authentication failed."
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDevLogin() {
    setError(null);
    setSubmitting(true);
    try {
      const res = await apiClient.devLogin("student@recall.local", "Recall Student");
      setToken(res.access_token);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Dev login failed.");
    } finally {
      setSubmitting(false);
    }
  }

  const hasOAuth = Boolean(providers?.google || providers?.github);

  return (
    <main className="grid min-h-screen grid-cols-1 bg-paper lg:grid-cols-12">
      <section className="flex flex-col justify-between border-b border-border bg-sidebar px-8 py-10 text-ink lg:col-span-5 lg:border-b-0 lg:border-r lg:px-12 lg:py-14">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-accent text-white">
            <BrandMark className="h-4 w-4" />
          </span>
          <span className="text-xl font-semibold tracking-tight">Recall</span>
        </div>

        <div className="my-10 space-y-6">
          <h1 className="text-3xl font-semibold leading-tight text-ink sm:text-4xl">
            Test what you actually understand, not what looks familiar.
          </h1>
          <ol className="space-y-4 border-t border-border pt-6 text-sm text-ink-muted">
            <li className="flex gap-3">
              <span className="font-mono text-xs font-medium text-accent">01</span>
              <span>Load your own PDFs, lecture notes, or pasted summaries.</span>
            </li>
            <li className="flex gap-3">
              <span className="font-mono text-xs font-medium text-accent">02</span>
              <span>Answer unaided before seeing any rubric or reference answer.</span>
            </li>
            <li className="flex gap-3">
              <span className="font-mono text-xs font-medium text-accent">03</span>
              <span>Inspect page-cited feedback, retry weak concepts, and track spaced reviews.</span>
            </li>
          </ol>
        </div>

        <p className="font-mono text-xs text-ink-muted">
          Source-grounded active recall · BYOK or free daily demo
        </p>
      </section>

      <section className="flex items-center justify-center px-6 py-12 lg:col-span-7">
        <div className="card-surface w-full max-w-md rounded-lg p-7 sm:p-8">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <h2 className="text-xl font-semibold text-ink">
              {tab === "signin" ? "Sign in" : "Create account"}
            </h2>
            <div className="inline-flex rounded-md border border-border bg-inset p-0.5 text-xs">
              <button
                type="button"
                onClick={() => {
                  setTab("signin");
                  setError(null);
                }}
                className={`rounded px-2.5 py-1 font-medium cursor-pointer ${
                  tab === "signin"
                    ? "bg-surface text-ink"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Sign in
              </button>
              <button
                type="button"
                onClick={() => {
                  setTab("register");
                  setError(null);
                }}
                className={`rounded px-2.5 py-1 font-medium cursor-pointer ${
                  tab === "register"
                    ? "bg-surface text-ink"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                Register
              </button>
            </div>
          </div>

          {error && (
            <div className="mt-4">
              <ErrorAlert message={error} />
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
            {tab === "register" && (
              <div>
                <label htmlFor="auth-name" className="block text-xs font-medium text-ink">
                  Full name
                </label>
                <input
                  id="auth-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-xs font-medium text-ink">
                Email
              </label>
              <input
                id="auth-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@university.edu"
                className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="block text-xs font-medium text-ink">
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={tab === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={tab === "register" ? "At least 8 characters" : "Enter password"}
                className="mt-1 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              />
            </div>

            <Button type="submit" disabled={submitting} className="w-full">
              {submitting
                ? "Please wait..."
                : tab === "register"
                  ? "Create account"
                  : "Sign in"}
            </Button>
          </form>

          {(hasOAuth || providers?.dev_login) && (
            <div className="mt-5 space-y-2.5 border-t border-border pt-4">
              {providers?.google && (
                <a
                  href={`${API_BASE}/auth/google/login`}
                  className="flex w-full items-center justify-center rounded-md border border-border bg-inset px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-zinc-700/60"
                >
                  Continue with Google
                </a>
              )}
              {providers?.github && (
                <a
                  href={`${API_BASE}/auth/github/login`}
                  className="flex w-full items-center justify-center rounded-md border border-border bg-inset px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-zinc-700/60"
                >
                  Continue with GitHub
                </a>
              )}
              {providers?.dev_login && (
                <Button
                  variant="secondary"
                  onClick={() => void handleDevLogin()}
                  disabled={submitting}
                  className="w-full"
                >
                  Instant Dev Sign-in (student@recall.local)
                </Button>
              )}
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
