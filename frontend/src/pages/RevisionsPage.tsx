import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AppShell } from "../components/AppShell";
import { Button } from "../components/ui/Button";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { ApiClientError, apiClient } from "../services/apiClient";
import type {
  AssessmentMode,
  DueConceptItem,
  RevisionAnalyticsResponse,
  ScheduleDayItem,
} from "../types/api";

export function RevisionsPage() {
  const { token, byok, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [dueItems, setDueItems] = useState<DueConceptItem[]>([]);
  const [schedule, setSchedule] = useState<ScheduleDayItem[]>([]);
  const [analytics, setAnalytics] = useState<RevisionAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [launching, setLaunching] = useState(false);
  const [quickMode, setQuickMode] = useState<AssessmentMode>("free_text");
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [byokDrawerOpen, setByokDrawerOpen] = useState(false);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [dueRes, schedRes, analyticsRes] = await Promise.all([
        apiClient.getDueRevisions(token),
        apiClient.getRevisionSchedule(token, 14),
        apiClient.getRevisionAnalytics(token),
      ]);
      setDueItems(dueRes);
      setSchedule(schedRes);
      setAnalytics(analyticsRes);
    } catch (err) {
      setError({
        message:
          err instanceof ApiClientError ? err.message : "Failed to load revision data.",
      });
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleQuickRevision() {
    if (!token || launching) return;
    setError(null);
    setLaunching(true);
    try {
      const sess = await apiClient.startQuickRevision(
        token,
        { limit: 5, assessment_mode: quickMode, strictness: "standard" },
        byok
      );
      await refreshUser();
      navigate(`/sessions/${sess.session_id}`);
    } catch (err) {
      setError({
        code: err instanceof ApiClientError ? err.code : undefined,
        message:
          err instanceof ApiClientError
            ? err.message
            : "Could not start quick revision session.",
      });
    } finally {
      setLaunching(false);
    }
  }

  const showKeyAction =
    error?.code === "DEMO_QUOTA_EXCEEDED" ||
    error?.code === "API_KEY_REQUIRED" ||
    error?.code === "INVALID_API_KEY";

  return (
    <AppShell byokOpen={byokDrawerOpen} onByokOpenChange={setByokDrawerOpen}>
      <div className="mx-auto max-w-5xl space-y-7 px-4 pt-8 pb-6 sm:px-8">
        <div className="flex flex-col gap-4 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-3xl font-semibold text-ink">Revision Hub</h1>
            <p className="mt-1 text-sm text-ink-muted">
              Spaced-repetition queue, upcoming review schedule, and concept gaps.
            </p>
          </div>
          {dueItems.length > 0 && (
            <div className="flex items-center gap-2">
              <select
                aria-label="Quick revision mode"
                value={quickMode}
                onChange={(e) => setQuickMode(e.target.value as AssessmentMode)}
                className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
              >
                <option value="free_text">Free text</option>
                <option value="mcq">Diagnostic MCQ</option>
                <option value="hybrid">Hybrid</option>
              </select>
              <Button onClick={handleQuickRevision} disabled={launching}>
                {launching ? "Preparing..." : `Revise due (${dueItems.length})`}
              </Button>
            </div>
          )}
        </div>

        {error && (
          <ErrorAlert
            code={error.code}
            message={error.message}
            actionLabel={showKeyAction ? "Add API Key" : undefined}
            onAction={showKeyAction ? () => setByokDrawerOpen(true) : undefined}
          />
        )}

        {loading ? (
          <div className="card-surface rounded-lg p-6 text-sm text-ink-muted">
            Loading revision schedule...
          </div>
        ) : (
          <>
            {analytics && (
              <section
                aria-label="Mastery overview"
                className="grid grid-cols-2 gap-3.5 sm:grid-cols-4"
              >
                <div className="card-surface rounded-lg px-4 py-3.5">
                  <div className="text-xs text-ink-muted">Demonstrated</div>
                  <div className="mt-1 font-mono text-2xl font-medium text-accent">
                    {analytics.demonstrated}
                    <span className="text-sm text-ink-muted">
                      {" "}
                      / {analytics.total_concepts}
                    </span>
                  </div>
                </div>
                <div className="card-surface rounded-lg px-4 py-3.5">
                  <div className="text-xs text-ink-muted">Needs review</div>
                  <div className="mt-1 font-mono text-2xl font-medium text-ink">
                    {analytics.needs_review}
                  </div>
                </div>
                <div className="card-surface rounded-lg px-4 py-3.5">
                  <div className="text-xs text-ink-muted">First-attempt accuracy</div>
                  <div className="mt-1 font-mono text-2xl font-medium text-ink">
                    {Math.round(analytics.first_attempt_accuracy * 100)}%
                  </div>
                </div>
                <div className="card-surface rounded-lg px-4 py-3.5">
                  <div className="text-xs text-ink-muted">Misconceptions</div>
                  <div className="mt-1 font-mono text-2xl font-medium text-status-incorrect">
                    {analytics.misconception_count}
                  </div>
                </div>
              </section>
            )}

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <section className="min-w-0 lg:col-span-7">
                <h2 className="text-lg font-semibold text-ink">Due for review</h2>
                {dueItems.length === 0 ? (
                  <div className="card-surface mt-2.5 rounded-lg px-5 py-6 text-sm text-ink-muted">
                    No concepts are due right now. Start a new session from your notes to test additional topics.
                    <div className="mt-3">
                      <Button variant="secondary" onClick={() => navigate("/")}>
                        Start new session
                      </Button>
                    </div>
                  </div>
                ) : (
                  <ul className="card-surface mt-2.5 divide-y divide-border rounded-lg">
                    {dueItems.map((item) => (
                      <li
                        key={item.concept_id}
                        className="flex flex-col gap-2 px-4 py-3.5 text-sm sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-ink">{item.topic}</div>
                          <div className="mt-0.5 font-mono text-xs text-ink-muted">
                            Streak: {item.streak} · Overdue: {item.overdue_hours}h
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          {item.misconception_flag && (
                            <StatusBadge status="misconception" />
                          )}
                          <StatusBadge status={item.mastery_state} />
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="min-w-0 space-y-6 lg:col-span-5">
                <div>
                  <h2 className="text-lg font-semibold text-ink">14-day schedule</h2>
                  {schedule.length === 0 ? (
                    <p className="mt-2.5 text-sm text-ink-muted">
                      No upcoming reviews scheduled yet.
                    </p>
                  ) : (
                    <ul className="card-surface mt-2.5 divide-y divide-border rounded-lg">
                      {schedule.map((day) => (
                        <li
                          key={day.date}
                          className="flex flex-col gap-1 px-4 py-3 text-sm"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-xs font-medium text-ink">
                              {day.date}
                            </span>
                            <span className="font-mono text-xs text-accent">
                              {day.due_count} {day.due_count === 1 ? "concept" : "concepts"}
                            </span>
                          </div>
                          <span className="text-xs text-ink-muted">
                            {day.topics.join(", ")}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {analytics && analytics.recurring_misconceptions.length > 0 && (
                  <div className="card-surface rounded-lg p-4">
                    <h2 className="text-base font-semibold text-ink">
                      Flagged misconceptions
                    </h2>
                    <ul className="mt-2 space-y-1.5 text-xs text-ink-muted">
                      {analytics.recurring_misconceptions.map((topic) => (
                        <li key={topic} className="font-medium text-status-incorrect">
                          {topic}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
