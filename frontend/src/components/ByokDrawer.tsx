import { useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import { ApiClientError, apiClient } from "../services/apiClient";
import type { ProviderName } from "../types/api";
import { Button } from "./ui/Button";
import { ErrorAlert } from "./ui/ErrorAlert";

interface ByokDrawerProps {
  open: boolean;
  onClose: () => void;
}

const PROVIDERS: { value: ProviderName; label: string; placeholder: string }[] = [
  { value: "groq", label: "Groq", placeholder: "gsk_..." },
  { value: "openai", label: "OpenAI", placeholder: "sk-..." },
  { value: "anthropic", label: "Anthropic", placeholder: "sk-ant-..." },
  { value: "gemini", label: "Google Gemini", placeholder: "AIza..." },
  { value: "ollama", label: "Local Ollama (no key)", placeholder: "Not required" },
];

export function ByokDrawer({ open, onClose }: ByokDrawerProps) {
  const { token, byok, setByok, user } = useAuth();
  const [provider, setProvider] = useState<ProviderName>(byok?.provider ?? "groq");
  const [apiKey, setApiKey] = useState<string>(byok?.apiKey ?? "");
  const [model, setModel] = useState<string>(byok?.model ?? "");
  const [testing, setTesting] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open) {
    return null;
  }

  async function handleValidateAndSave(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);

    if (provider !== "ollama" && !apiKey.trim()) {
      setErrorMsg("Enter an API key for the selected provider, or switch to Ollama.");
      return;
    }

    if (!token) {
      setErrorMsg("Sign in before validating an API key.");
      return;
    }

    setTesting(true);
    try {
      const res = await apiClient.validateProvider(token, {
        provider,
        api_key: provider === "ollama" ? null : apiKey.trim(),
        model: model.trim() || null,
      });
      setByok({
        provider: res.provider,
        apiKey: provider === "ollama" ? "" : apiKey.trim(),
        model: model.trim() || res.model,
      });
      setStatusMsg(`Verified ${res.provider} (${res.model}). Active for this session.`);
    } catch (err) {
      const msg =
        err instanceof ApiClientError
          ? err.message
          : "Could not reach the backend to validate the key.";
      setErrorMsg(msg);
    } finally {
      setTesting(false);
    }
  }

  function handleClear() {
    setByok(null);
    setApiKey("");
    setModel("");
    setErrorMsg(null);
    setStatusMsg("Cleared custom key. Using free daily demo quota.");
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/60"
      role="dialog"
      aria-modal="true"
      aria-label="Model & API Key Settings"
    >
      <div className="flex h-full w-full max-w-md flex-col overflow-x-hidden overflow-y-auto border-l border-border bg-surface p-6">
        <div className="flex items-center justify-between border-b border-border pb-4">
          <h2 className="text-xl font-semibold text-ink">Model & API Key</h2>
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
        </div>

        <div className="mt-4 space-y-5 text-sm">
          {user && (
            <div className="rounded-md border border-border bg-inset px-3.5 py-2.5 text-ink">
              <div className="font-medium">
                Demo quota: {user.demo_calls_remaining} of {user.free_tier_daily_limit} calls left today
              </div>
              <p className="mt-1 text-xs text-ink-muted">
                Paste your own API key below for unlimited sessions. Keys stay in browser memory only and are cleared on sign out.
              </p>
            </div>
          )}

          {errorMsg && <ErrorAlert message={errorMsg} />}
          {statusMsg && (
            <div className="rounded-md border border-sky-500/35 bg-sky-500/15 px-3.5 py-2.5 text-sky-200">
              {statusMsg}
            </div>
          )}

          <form onSubmit={handleValidateAndSave} className="space-y-4">
            <div>
              <label htmlFor="byok-provider" className="block font-medium text-ink">
                Provider
              </label>
              <select
                id="byok-provider"
                value={provider}
                onChange={(e) => setProvider(e.target.value as ProviderName)}
                className="mt-1.5 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              >
                {PROVIDERS.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>

            {provider !== "ollama" && (
              <div>
                <label htmlFor="byok-key" className="block font-medium text-ink">
                  API Key
                </label>
                <input
                  id="byok-key"
                  type="password"
                  autoComplete="off"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={
                    PROVIDERS.find((p) => p.value === provider)?.placeholder ?? ""
                  }
                  className="mt-1.5 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-sm text-ink focus:border-accent focus:outline-none"
                />
              </div>
            )}

            <div>
              <label htmlFor="byok-model" className="block font-medium text-ink">
                Model (optional)
              </label>
              <input
                id="byok-model"
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="Leave blank for provider default"
                className="mt-1.5 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-sm text-ink focus:border-accent focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-2 pt-2">
              <Button type="submit" disabled={testing}>
                {testing ? "Validating..." : "Test & Use Key"}
              </Button>
              {byok && (
                <Button variant="secondary" onClick={handleClear}>
                  Clear Key
                </Button>
              )}
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
