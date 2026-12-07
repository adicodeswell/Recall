import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import { BrandMark, GitHubLogo, GoogleLogo } from "../components/ui/Icons";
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

  const hasOAuth = Boolean(providers?.google || providers?.github);

  return (
    <main className="relative grid min-h-screen grid-cols-1 overflow-hidden bg-paper lg:grid-cols-12">
      {/* Abstract Motif 1: Top-right architectural arcs & dot matrix */}
      <svg
        viewBox="0 0 360 320"
        fill="none"
        aria-hidden="true"
        className="pointer-events-none absolute right-0 top-0 z-10 hidden h-[280px] w-[320px] text-accent lg:block"
      >
        <path
          d="M120 0 C140 130, 230 210, 360 230"
          stroke="currentColor"
          strokeOpacity="0.32"
          strokeWidth="1.5"
        />
        <path
          d="M185 0 C200 95, 265 155, 360 170"
          stroke="currentColor"
          strokeOpacity="0.22"
          strokeWidth="1.25"
          strokeDasharray="5 5"
        />
        <circle cx="222" cy="148" r="4" fill="currentColor" fillOpacity="0.45" />
        <circle cx="290" cy="148" r="2.5" fill="currentColor" fillOpacity="0.35" />
        <circle cx="290" cy="112" r="2.5" fill="currentColor" fillOpacity="0.25" />
        <circle cx="326" cy="112" r="2.5" fill="currentColor" fillOpacity="0.35" />
        <circle cx="326" cy="76" r="2.5" fill="currentColor" fillOpacity="0.25" />
      </svg>

      {/* Left Editorial Panel */}
      <section className="flex flex-col justify-between border-b border-border bg-sidebar px-8 py-10 text-ink lg:col-span-5 lg:border-b-0 lg:border-r lg:px-12 lg:py-14">
        <div className="relative z-20 flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-accent text-white">
            <BrandMark className="h-4 w-4" />
          </span>
          <span className="text-xl font-semibold tracking-tight">Recall</span>
        </div>

        <div className="relative z-20 my-10 space-y-8">
          <div className="space-y-2.5">
            <h1 className="text-3xl font-semibold leading-tight text-ink sm:text-4xl">
              Know what you actually understand.
            </h1>
            <p className="text-sm text-ink-muted">
              Source-grounded active recall from your own notes.
            </p>
          </div>

          <ol className="space-y-3 border-t border-border pt-6 text-sm text-ink-muted">
            <li className="flex items-center gap-3">
              <span className="font-mono text-xs font-medium text-accent">01</span>
              <span>Test recall before seeing answers</span>
            </li>
            <li className="flex items-center gap-3">
              <span className="font-mono text-xs font-medium text-accent">02</span>
              <span>Pinpoint gaps with exact page citations</span>
            </li>
            <li className="flex items-center gap-3">
              <span className="font-mono text-xs font-medium text-accent">03</span>
              <span>Revisit weak concepts on schedule</span>
            </li>
          </ol>
        </div>

        <div />
      </section>

      {/* Right Sign-In Card */}
      <section className="relative z-20 flex items-center justify-center px-6 py-12 lg:col-span-7">
        <div className="card-surface w-full max-w-md rounded-lg p-7 sm:p-8">
          <div className="flex items-center justify-between gap-3 border-b border-border pb-4">
            <div className="min-w-0">
              <h2 className="text-xl font-semibold text-ink">
                {tab === "signin" ? "Welcome back" : "Create account"}
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                {tab === "signin"
                  ? "Access your library and schedule."
                  : "Track your notes and concept gaps."}
              </p>
            </div>
            <div className="inline-flex shrink-0 rounded-md border border-border bg-inset p-0.5 text-xs">
              <button
                type="button"
                onClick={() => {
                  setTab("signin");
                  setError(null);
                }}
                className={`whitespace-nowrap rounded px-2.5 py-1 font-medium transition-colors cursor-pointer ${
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
                className={`whitespace-nowrap rounded px-2.5 py-1 font-medium transition-colors cursor-pointer ${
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
                  className="mt-1.5 w-full rounded-md border border-border bg-paper/70 px-3 py-2 text-sm text-ink focus:border-accent focus:bg-surface focus:outline-none"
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
                className="mt-1.5 w-full rounded-md border border-border bg-paper/70 px-3 py-2 text-sm text-ink focus:border-accent focus:bg-surface focus:outline-none"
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
                placeholder={tab === "register" ? "At least 8 characters" : "Enter your password"}
                className="mt-1.5 w-full rounded-md border border-border bg-paper/70 px-3 py-2 text-sm text-ink focus:border-accent focus:bg-surface focus:outline-none"
              />
            </div>

            <Button type="submit" disabled={submitting} className="w-full py-2.5">
              {submitting
                ? "Please wait..."
                : tab === "register"
                  ? "Create account"
                  : "Sign in"}
            </Button>
          </form>

          {hasOAuth && (
            <div className="mt-5 space-y-2.5">
              <div className="relative flex items-center pb-1">
                <div className="flex-grow border-t border-border" />
                <span className="mx-3 shrink-0 text-xs text-ink-muted">
                  or continue with
                </span>
                <div className="flex-grow border-t border-border" />
              </div>

              {providers?.google && (
                <a
                  href={`${API_BASE}/auth/google/login`}
                  className="flex w-full items-center justify-center gap-2.5 rounded-md border border-border bg-inset px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:border-zinc-500 hover:bg-zinc-700/60"
                >
                  <GoogleLogo className="h-4 w-4 shrink-0" />
                  <span>Continue with Google</span>
                </a>
              )}
              {providers?.github && (
                <a
                  href={`${API_BASE}/auth/github/login`}
                  className="flex w-full items-center justify-center gap-2.5 rounded-md border border-border bg-inset px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:border-zinc-500 hover:bg-zinc-700/60"
                >
                  <GitHubLogo className="h-4 w-4 shrink-0" />
                  <span>Continue with GitHub</span>
                </a>
              )}
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
