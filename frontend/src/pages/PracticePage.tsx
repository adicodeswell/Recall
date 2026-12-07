import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AppShell } from "../components/AppShell";
import { Button } from "../components/ui/Button";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { ApiClientError, apiClient } from "../services/apiClient";
import type {
  FeedbackResponse,
  SessionResponse,
  SessionSummaryResponse,
} from "../types/api";

export function PracticePage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { token, byok, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [session, setSession] = useState<SessionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [currentIndex, setCurrentIndex] = useState(0);

  const [answerText, setAnswerText] = useState("");
  const [selectedOptionId, setSelectedOptionId] = useState<string | null>(null);
  const [confidence, setConfidence] = useState<number | null>(null);
  const [hint, setHint] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<FeedbackResponse | null>(null);
  const [openCitationIds, setOpenCitationIds] = useState<Record<string, boolean>>({});
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [retryingSession, setRetryingSession] = useState(false);
  const [summary, setSummary] = useState<SessionSummaryResponse | null>(null);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [byokDrawerOpen, setByokDrawerOpen] = useState(false);

  const loadSession = useCallback(async () => {
    if (!token || !sessionId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.getSession(token, sessionId);
      setSession(data);
      setCurrentIndex(0);
      setFeedback(null);
      setSummary(null);
      setAnswerText("");
      setSelectedOptionId(null);
      setHint(null);
      setConfidence(null);
      setSecondsLeft(data.config.timed_seconds_per_question);
    } catch (err) {
      setError({
        message: err instanceof ApiClientError ? err.message : "Failed to load session.",
      });
    } finally {
      setLoading(false);
    }
  }, [token, sessionId]);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  useEffect(() => {
    if (secondsLeft === null || feedback !== null || summary !== null) {
      return;
    }
    if (secondsLeft <= 0) {
      return;
    }
    const timer = window.setTimeout(() => {
      setSecondsLeft((prev) => (prev !== null ? Math.max(0, prev - 1) : null));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [secondsLeft, feedback, summary]);

  const currentQuestion = session?.questions[currentIndex] ?? null;

  async function handleHint() {
    if (!token || !sessionId || !currentQuestion) return;
    setError(null);
    try {
      const res = await apiClient.requestHint(
        token,
        sessionId,
        currentQuestion.question_id
      );
      setHint(res.hint);
    } catch (err) {
      setError({
        message: err instanceof ApiClientError ? err.message : "Could not load hint.",
      });
    }
  }

  async function handleSubmit(isSkipped: boolean) {
    if (!token || !sessionId || !currentQuestion || submitting) return;

    if (!isSkipped && currentQuestion.question_type === "mcq" && !selectedOptionId) {
      setError({ message: "Select an option before submitting, or skip the question." });
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const res = await apiClient.submitAnswer(
        token,
        sessionId,
        currentQuestion.question_id,
        {
          answer_text: currentQuestion.question_type === "free_text" ? answerText : null,
          selected_option_id:
            currentQuestion.question_type === "mcq" ? selectedOptionId : null,
          is_skipped: isSkipped,
          confidence_level: confidence,
        },
        byok
      );
      setFeedback(res);
      await refreshUser();
    } catch (err) {
      if (err instanceof ApiClientError) {
        const preserved =
          err.details &&
          !Array.isArray(err.details) &&
          typeof err.details.preserved_answer === "string"
            ? err.details.preserved_answer
            : null;
        if (preserved !== null) {
          setAnswerText(preserved);
        }
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Evaluation failed. Your answer was preserved." });
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleNext() {
    if (!session || !token || !sessionId) return;
    if (currentIndex + 1 < session.questions.length) {
      setCurrentIndex((i) => i + 1);
      setAnswerText("");
      setSelectedOptionId(null);
      setConfidence(null);
      setHint(null);
      setFeedback(null);
      setError(null);
      setOpenCitationIds({});
      setSecondsLeft(session.config.timed_seconds_per_question);
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }

    try {
      const sum = await apiClient.getSessionSummary(token, sessionId);
      setSummary(sum);
    } catch (err) {
      setError({
        message: err instanceof ApiClientError ? err.message : "Failed to load summary.",
      });
    }
  }

  async function handleRetryWeak() {
    if (!token || !sessionId || retryingSession) return;
    setError(null);
    setRetryingSession(true);
    try {
      const retrySess = await apiClient.retryWeakConcepts(token, sessionId, byok);
      await refreshUser();
      navigate(`/sessions/${retrySess.session_id}`);
    } catch (err) {
      setError({
        code: err instanceof ApiClientError ? err.code : undefined,
        message:
          err instanceof ApiClientError
            ? err.message
            : "Could not create weak-concept retry session.",
      });
    } finally {
      setRetryingSession(false);
    }
  }

  const showKeyAction =
    error?.code === "DEMO_QUOTA_EXCEEDED" ||
    error?.code === "API_KEY_REQUIRED" ||
    error?.code === "INVALID_API_KEY";

  const progressPct =
    session && session.total_questions > 0
      ? Math.round(((currentIndex + (feedback ? 1 : 0)) / session.total_questions) * 100)
      : 0;

  return (
    <AppShell byokOpen={byokDrawerOpen} onByokOpenChange={setByokDrawerOpen}>
      <div className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
        {loading && (
          <div className="card-surface rounded-lg p-6 text-sm text-ink-muted">
            Loading practice session...
          </div>
        )}

        {error && (
          <div className="mb-5">
            <ErrorAlert
              code={error.code}
              message={error.message}
              actionLabel={showKeyAction ? "Add API Key" : undefined}
              onAction={showKeyAction ? () => setByokDrawerOpen(true) : undefined}
            />
          </div>
        )}

        {/* Session Summary */}
        {summary && (
          <section className="space-y-6">
            <div className="border-b border-border pb-4">
              <h1 className="text-3xl font-semibold text-ink">Session complete</h1>
              <p className="mt-1 font-mono text-xs text-ink-muted">
                {summary.total_questions} questions · First-attempt accuracy:{" "}
                {Math.round(summary.first_attempt_accuracy * 100)}%
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-5">
              {(
                [
                  ["Correct", summary.correct],
                  ["Partial", summary.partial],
                  ["Incorrect", summary.incorrect],
                  ["Skipped", summary.skipped],
                  ["Needs review", summary.needs_review],
                ] as const
              ).map(([label, count]) => (
                <div key={label} className="card-surface rounded-lg px-3.5 py-3">
                  <div className="text-xs text-ink-muted">{label}</div>
                  <div className="mt-0.5 font-mono text-xl font-medium text-ink">
                    {count}
                  </div>
                </div>
              ))}
            </div>

            <div className="card-surface rounded-lg p-5">
              <h2 className="text-lg font-semibold text-ink">Concept coverage</h2>
              <ul className="mt-3 divide-y divide-border">
                {Object.entries(summary.concept_statuses).map(([topicName, status]) => (
                  <li
                    key={topicName}
                    className="flex items-center justify-between py-2.5 text-sm first:pt-0 last:pb-0"
                  >
                    <span className="font-medium text-ink">{topicName}</span>
                    <StatusBadge status={status} />
                  </li>
                ))}
              </ul>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {summary.weak_topics.length > 0 && (
                <Button onClick={handleRetryWeak} disabled={retryingSession}>
                  {retryingSession
                    ? "Generating fresh questions..."
                    : "Retry weak concepts"}
                </Button>
              )}
              <Button variant="secondary" onClick={() => navigate("/")}>
                Start new session
              </Button>
              <Button variant="ghost" onClick={() => navigate("/revisions")}>
                Open Revision Hub
              </Button>
            </div>
          </section>
        )}

        {/* Active Question & Feedback */}
        {!loading && session && currentQuestion && !summary && (
          <section className="space-y-5">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-xs text-ink-muted">
                <span>
                  Question {currentIndex + 1} of {session.total_questions} ·{" "}
                  <span className="text-ink">{currentQuestion.topic}</span>
                </span>
                <div className="flex items-center gap-3">
                  {secondsLeft !== null && (
                    <span className={secondsLeft === 0 ? "text-status-incorrect" : "text-ink"}>
                      {secondsLeft}s
                    </span>
                  )}
                  <span className="rounded bg-inset px-2 py-0.5 uppercase">
                    {currentQuestion.difficulty}
                  </span>
                </div>
              </div>
              <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-border">
                <div
                  className="h-full bg-accent transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
            </div>

            {session.insufficient_evidence_note && currentIndex === 0 && (
              <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
                {session.insufficient_evidence_note}
              </div>
            )}

            <div className="card-surface rounded-lg p-6 space-y-5">
              <h1 className="text-2xl font-medium leading-snug text-ink">
                {currentQuestion.question}
              </h1>

              {hint && (
                <div className="rounded-md border border-accent-border bg-accent-soft px-3.5 py-2.5 text-sm text-ink">
                  <span className="font-medium text-accent">Hint: </span>
                  {hint}
                </div>
              )}

              {!feedback ? (
                <div className="space-y-4">
                  {currentQuestion.question_type === "free_text" ? (
                    <div>
                      <label htmlFor="answer-box" className="sr-only">
                        Your explanation
                      </label>
                      <textarea
                        id="answer-box"
                        autoFocus
                        rows={6}
                        value={answerText}
                        onChange={(e) => setAnswerText(e.target.value)}
                        placeholder="Write your explanation unaided..."
                        className="w-full rounded-md border border-border bg-paper/50 p-3.5 text-sm leading-relaxed text-ink focus:border-accent focus:bg-surface focus:outline-none"
                      />
                    </div>
                  ) : (
                    <fieldset className="space-y-2">
                      <legend className="sr-only">Choose one option</legend>
                      {currentQuestion.options.map((opt, idx) => {
                        const selected = selectedOptionId === opt.option_id;
                        return (
                          <label
                            key={opt.option_id}
                            className={`flex items-start gap-3 rounded-md border px-3.5 py-3 text-sm transition-colors cursor-pointer ${
                              selected
                                ? "border-accent bg-accent-soft ring-1 ring-accent"
                                : "border-border bg-surface hover:bg-inset/70"
                            }`}
                          >
                            <input
                              type="radio"
                              name="mcq-option"
                              checked={selected}
                              onChange={() => setSelectedOptionId(opt.option_id)}
                              className="mt-0.5 h-4 w-4 accent-accent"
                            />
                            <span className="font-mono text-xs text-ink-muted">
                              {idx + 1}.
                            </span>
                            <span className="text-ink">{opt.text}</span>
                          </label>
                        );
                      })}
                    </fieldset>
                  )}

                  {session.config.require_confidence_rating && (
                    <div className="flex items-center gap-2 text-xs text-ink-muted">
                      <span>Confidence (1–5):</span>
                      {[1, 2, 3, 4, 5].map((level) => (
                        <button
                          key={level}
                          type="button"
                          onClick={() => setConfidence(level)}
                          className={`h-7 w-7 rounded border font-mono text-xs transition-colors cursor-pointer ${
                            confidence === level
                              ? "border-accent bg-accent text-surface"
                              : "border-border bg-surface text-ink hover:bg-inset"
                          }`}
                        >
                          {level}
                        </button>
                      ))}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-2.5 border-t border-border pt-4">
                    <Button
                      onClick={() => void handleSubmit(false)}
                      disabled={submitting}
                    >
                      {submitting ? "Evaluating..." : "Submit answer"}
                    </Button>
                    {session.config.allow_hints && !hint && (
                      <Button
                        variant="secondary"
                        onClick={handleHint}
                        disabled={submitting}
                      >
                        Hint
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      onClick={() => void handleSubmit(true)}
                      disabled={submitting}
                    >
                      Skip / I don&apos;t know
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="space-y-4 border-t border-border pt-5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <StatusBadge status={feedback.verdict} />
                      {feedback.hint_used && (
                        <span className="font-mono text-xs text-ink-muted">
                          Hint used
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-xs text-ink-muted">
                      {feedback.processing_ms} ms
                    </span>
                  </div>

                  <div className="space-y-3 text-sm">
                    <div>
                      <div className="font-medium text-ink">Evaluation</div>
                      <p className="mt-1 leading-relaxed text-ink-muted">
                        {feedback.explanation}
                      </p>
                    </div>

                    {feedback.improvement && (
                      <div>
                        <div className="font-medium text-ink">What to improve</div>
                        <p className="mt-1 leading-relaxed text-ink-muted">
                          {feedback.improvement}
                        </p>
                      </div>
                    )}

                    {feedback.points.length > 0 && (
                      <div>
                        <div className="font-medium text-ink">Rubric points</div>
                        <div className="mt-1.5 flex flex-wrap gap-2">
                          {feedback.points.map((pt) => (
                            <StatusBadge
                              key={pt.point_index}
                              status={pt.status}
                              label={`Point ${pt.point_index + 1}: ${pt.status}`}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="rounded-md border border-border bg-inset px-4 py-3">
                      <div className="text-xs font-medium text-ink-muted">
                        Reference answer
                      </div>
                      <p className="mt-1 text-sm leading-relaxed text-ink">
                        {feedback.reference_answer}
                      </p>
                    </div>

                    {feedback.citations.length > 0 && (
                      <div className="space-y-2">
                        <div className="text-xs font-medium text-ink-muted">
                          Source citations
                        </div>
                        {feedback.citations.map((cite) => {
                          const isOpen = Boolean(openCitationIds[cite.chunk_id]);
                          return (
                            <div
                              key={cite.chunk_id}
                              className="rounded-md border border-border bg-paper/60 px-3.5 py-2.5"
                            >
                              <div className="flex items-center justify-between gap-2 text-xs">
                                <span className="font-mono text-ink">
                                  {cite.source_name} · Page {cite.page_number}
                                </span>
                                <button
                                  type="button"
                                  onClick={() =>
                                    setOpenCitationIds((prev) => ({
                                      ...prev,
                                      [cite.chunk_id]: !prev[cite.chunk_id],
                                    }))
                                  }
                                  className="font-medium text-accent hover:underline cursor-pointer"
                                >
                                  {isOpen ? "Hide excerpt" : "View supporting excerpt"}
                                </button>
                              </div>
                              {isOpen && (
                                <blockquote className="mt-2 break-words border-l-2 border-accent-border pl-3 text-xs leading-relaxed text-ink-muted">
                                  {cite.excerpt}
                                </blockquote>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <div className="pt-2">
                    <Button onClick={handleNext}>
                      {currentIndex + 1 < session.questions.length
                        ? "Next question"
                        : "View session summary"}
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </section>
        )}
      </div>
    </AppShell>
  );
}
