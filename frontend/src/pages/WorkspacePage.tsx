import {
  useCallback,
  useEffect,
  useState,
  type DragEvent,
  type FormEvent,
} from "react";
import { useNavigate } from "react-router-dom";
import { AppShell } from "../components/AppShell";
import { Button } from "../components/ui/Button";
import { ErrorAlert } from "../components/ui/ErrorAlert";
import {
  CheckIcon,
  ChevronIcon,
  FileTextIcon,
  LibraryIcon,
  UploadIcon,
} from "../components/ui/Icons";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { ApiClientError, apiClient } from "../services/apiClient";
import type {
  AssessmentMode,
  DepthFocus,
  DifficultyLevel,
  DocumentSummary,
  DueConceptItem,
  GradingStrictness,
} from "../types/api";

type InputTab = "upload" | "paste" | "library";

const ASSESSMENT_MODES: {
  value: AssessmentMode;
  title: string;
  description: string;
}[] = [
  {
    value: "free_text",
    title: "Free text",
    description: "Explain concepts unaided in your own words.",
  },
  {
    value: "mcq",
    title: "Diagnostic MCQ",
    description: "Spot subtle misconceptions with targeted distractors.",
  },
  {
    value: "hybrid",
    title: "Hybrid",
    description: "Warm up with MCQs, then defend with written reasoning.",
  },
  {
    value: "paired",
    title: "Paired",
    description: "Tests both the core mechanism and a real application.",
  },
  {
    value: "rapid_fire",
    title: "Rapid fire",
    description: "Short, focused recall prompts for quick review.",
  },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDateLabel(iso?: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function WorkspacePage() {
  const { token, byok, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [tab, setTab] = useState<InputTab>("upload");
  const [library, setLibrary] = useState<DocumentSummary[]>([]);
  const [dueItems, setDueItems] = useState<DueConceptItem[]>([]);
  const [loadingSide, setLoadingSide] = useState(false);

  // Input source state
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [subjectTag, setSubjectTag] = useState("");
  const [pastedTitle, setPastedTitle] = useState("");
  const [pastedText, setPastedText] = useState("");
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);

  // Session configuration
  const [topic, setTopic] = useState("");
  const [mode, setMode] = useState<AssessmentMode>("free_text");
  const [questionCount, setQuestionCount] = useState(5);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [startPage, setStartPage] = useState("");
  const [endPage, setEndPage] = useState("");
  const [chunkSize, setChunkSize] = useState("");
  const [chunkOverlap, setChunkOverlap] = useState("");
  const [depthFocus, setDepthFocus] = useState<DepthFocus>("mixed");
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("mixed");
  const [strictness, setStrictness] = useState<GradingStrictness>("standard");
  const [allowHints, setAllowHints] = useState(true);
  const [requireConfidence, setRequireConfidence] = useState(false);
  const [timedSeconds, setTimedSeconds] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [statusStep, setStatusStep] = useState<string | null>(null);
  const [statusDetail, setStatusDetail] = useState<string | null>(null);
  const [libraryAddOpen, setLibraryAddOpen] = useState(false);
  const [libraryFile, setLibraryFile] = useState<File | null>(null);
  const [librarySubject, setLibrarySubject] = useState("");
  const [libraryUploading, setLibraryUploading] = useState(false);
  const [libraryNotice, setLibraryNotice] = useState<string | null>(null);
  const [error, setError] = useState<{ code?: string; message: string } | null>(null);
  const [byokDrawerOpen, setByokDrawerOpen] = useState(false);

  const loadWorkspaceContext = useCallback(async () => {
    if (!token) return;
    setLoadingSide(true);
    try {
      const [docs, due] = await Promise.all([
        apiClient.listDocuments(token),
        apiClient.getDueRevisions(token),
      ]);
      setLibrary(docs);
      setDueItems(due);
    } catch {
      // Non-blocking background context
    } finally {
      setLoadingSide(false);
    }
  }, [token]);

  useEffect(() => {
    void loadWorkspaceContext();
  }, [loadWorkspaceContext]);

  function handleDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) {
      setFile(dropped);
    }
  }

  function toggleDocSelection(docId: string) {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  }

  async function handleDeleteDoc(docId: string) {
    if (!token) return;
    try {
      await apiClient.deleteDocument(token, docId);
      setLibrary((prev) => prev.filter((d) => d.document_id !== docId));
      setSelectedDocIds((prev) => prev.filter((id) => id !== docId));
    } catch (err) {
      setError({
        message: err instanceof ApiClientError ? err.message : "Failed to delete document.",
      });
    }
  }

  async function handleAddToLibrary() {
    if (!token || !libraryFile || libraryUploading) return;
    setError(null);
    setLibraryNotice(null);
    setLibraryUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", libraryFile);
      if (librarySubject.trim()) {
        formData.append("subject_tag", librarySubject.trim());
      }
      if (startPage.trim()) formData.append("start_page", startPage.trim());
      if (endPage.trim()) formData.append("end_page", endPage.trim());
      if (chunkSize.trim()) formData.append("chunk_size", chunkSize.trim());
      if (chunkOverlap.trim()) formData.append("chunk_overlap", chunkOverlap.trim());

      const ingested = await apiClient.ingestFile(token, formData);
      await loadWorkspaceContext();
      setSelectedDocIds((prev) =>
        prev.includes(ingested.document_id) ? prev : [ingested.document_id, ...prev]
      );
      setLibraryNotice(
        ingested.already_existed
          ? `Reused existing index for ${ingested.source_name}.`
          : `Indexed ${ingested.source_name} (${ingested.page_count} pages, ${ingested.chunk_count} chunks) and saved to your library.`
      );
      setLibraryFile(null);
      setLibrarySubject("");
      setLibraryAddOpen(false);
    } catch (err) {
      setError({
        code: err instanceof ApiClientError ? err.code : undefined,
        message:
          err instanceof ApiClientError
            ? err.message
            : "Failed to index document into library.",
      });
    } finally {
      setLibraryUploading(false);
    }
  }

  async function handleStartSession(e: FormEvent) {
    e.preventDefault();
    if (!token || submitting) return;

    setError(null);
    setSubmitting(true);

    try {
      let targetDocIds: string[] = [];

      if (tab === "upload") {
        if (!file) {
          setError({ message: "Choose or drop a PDF, TXT, MD, or DOCX file first." });
          setSubmitting(false);
          return;
        }
        setStatusStep("Reading, chunking, and embedding your study material...");
        setStatusDetail(
          "Large textbooks can take 10–25 seconds on first upload. Once indexed, future sessions start faster."
        );
        const formData = new FormData();
        formData.append("file", file);
        if (subjectTag.trim()) formData.append("subject_tag", subjectTag.trim());
        if (startPage.trim()) formData.append("start_page", startPage.trim());
        if (endPage.trim()) formData.append("end_page", endPage.trim());
        if (chunkSize.trim()) formData.append("chunk_size", chunkSize.trim());
        if (chunkOverlap.trim()) formData.append("chunk_overlap", chunkOverlap.trim());

        const ingested = await apiClient.ingestFile(token, formData);
        targetDocIds = [ingested.document_id];
        void loadWorkspaceContext();
      } else if (tab === "paste") {
        if (!pastedText.trim()) {
          setError({ message: "Paste your study notes before starting." });
          setSubmitting(false);
          return;
        }
        setStatusStep("Chunking and indexing your pasted notes...");
        setStatusDetail("Preparing searchable sections for question generation.");
        const ingested = await apiClient.ingestText(token, {
          title: pastedTitle.trim() || "Pasted Notes",
          subject_tag: subjectTag.trim() || null,
          text: pastedText.trim(),
          chunk_size: chunkSize.trim() ? Number(chunkSize) : null,
          chunk_overlap: chunkOverlap.trim() ? Number(chunkOverlap) : null,
        });
        targetDocIds = [ingested.document_id];
        void loadWorkspaceContext();
      } else {
        if (selectedDocIds.length === 0) {
          setError({ message: "Select at least one document from your library." });
          setSubmitting(false);
          return;
        }
        targetDocIds = selectedDocIds;
      }

      setStatusStep("Selecting primary sections and generating questions...");
      setStatusDetail(
        "Verifying source citations and hiding rubrics. This may take a few seconds."
      );
      const session = await apiClient.createSession(
        token,
        {
          document_ids: targetDocIds,
          topic: topic.trim() || null,
          assessment_mode: mode,
          depth_focus: depthFocus,
          difficulty,
          question_count: questionCount,
          strictness,
          allow_hints: allowHints,
          require_confidence_rating: requireConfidence,
          timed_seconds_per_question: timedSeconds.trim()
            ? Number(timedSeconds)
            : null,
        },
        byok
      );

      await refreshUser();
      navigate(`/sessions/${session.session_id}`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ code: err.code, message: err.message });
      } else {
        setError({ message: "Failed to start revision session." });
      }
    } finally {
      setSubmitting(false);
      setStatusStep(null);
      setStatusDetail(null);
    }
  }

  const showKeyAction =
    error?.code === "DEMO_QUOTA_EXCEEDED" ||
    error?.code === "API_KEY_REQUIRED" ||
    error?.code === "INVALID_API_KEY";

  return (
    <AppShell byokOpen={byokDrawerOpen} onByokOpenChange={setByokDrawerOpen}>
      <div className="mx-auto max-w-6xl px-4 pt-8 pb-6 sm:px-8">
        <div className="border-b border-border pb-3">
          <h1 className="text-2xl font-semibold text-ink sm:text-3xl">
            Start a revision session
          </h1>
          <p className="mt-1 text-sm text-ink-muted">
            Turn your notes into a focused diagnostic check. Answer unaided first, then review page-cited feedback.
          </p>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Primary Session Builder */}
          <form onSubmit={handleStartSession} className="min-w-0 space-y-4 lg:col-span-8">
            {error && (
              <ErrorAlert
                code={error.code}
                message={error.message}
                actionLabel={showKeyAction ? "Add API Key" : undefined}
                onAction={showKeyAction ? () => setByokDrawerOpen(true) : undefined}
              />
            )}

            {/* Step 1: Study Material Card */}
            <section className="card-surface rounded-lg p-4" aria-label="Study material">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
                <h2 className="text-lg font-semibold text-ink">1. Study material</h2>
                <div className="inline-flex max-w-full flex-wrap rounded-md border border-border bg-inset p-0.5">
                  {(
                    [
                      ["upload", "Upload file", UploadIcon],
                      ["paste", "Paste notes", FileTextIcon],
                      ["library", `My library (${library.length})`, LibraryIcon],
                    ] as const
                  ).map(([key, label, Icon]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setTab(key)}
                      className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                        tab === key
                          ? "bg-surface text-accent shadow-xs"
                          : "text-ink-muted hover:text-ink"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-4">
                {tab === "upload" && (
                  <div className="space-y-3">
                    <label
                      onDragOver={(e) => {
                        e.preventDefault();
                        setDragging(true);
                      }}
                      onDragLeave={() => setDragging(false)}
                      onDrop={handleDrop}
                      className={`relative flex flex-col items-center justify-center overflow-hidden rounded-lg border-2 border-dashed px-5 py-4 text-center transition-colors cursor-pointer ${
                        dragging
                          ? "border-accent bg-accent-soft"
                          : file
                            ? "border-accent-border bg-accent-soft/60"
                            : "border-border bg-inset/60 hover:border-zinc-500"
                      }`}
                    >
                      <input
                        type="file"
                        accept=".pdf,.txt,.md,.docx"
                        onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                        className="sr-only"
                      />
                      <span className="flex h-10 w-10 items-center justify-center rounded-full border border-border bg-surface text-accent shadow-xs">
                        {file ? <CheckIcon className="h-5 w-5" /> : <UploadIcon className="h-5 w-5" />}
                      </span>
                      {file ? (
                        <div className="mt-3">
                          <div className="text-sm font-medium text-ink">{file.name}</div>
                          <div className="mt-0.5 font-mono text-xs text-ink-muted">
                            {formatBytes(file.size)} · Click or drop to replace
                          </div>
                        </div>
                      ) : (
                        <div className="mt-3">
                          <div className="text-sm font-medium text-ink">
                            Drop your study notes here, or click to browse
                          </div>
                          <div className="mt-1 font-mono text-xs text-ink-muted">
                            PDF · TXT · MD · DOCX (up to 50 MB, 1,500 pages)
                          </div>
                        </div>
                      )}
                    </label>

                    <div className="flex items-center gap-3">
                      <input
                        type="text"
                        value={subjectTag}
                        onChange={(e) => setSubjectTag(e.target.value)}
                        placeholder="Subject tag (optional, e.g. Operating Systems)"
                        className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      {file && (
                        <Button variant="ghost" onClick={() => setFile(null)} className="shrink-0 text-xs">
                          Clear
                        </Button>
                      )}
                    </div>
                    {file && library.some((d) => d.source_name === file.name) && (
                      <p className="text-xs text-ink-muted">
                        A file named <span className="font-mono text-ink">{file.name}</span> is already in your library. If unchanged, the existing index will be reused automatically.
                      </p>
                    )}
                  </div>
                )}

                {tab === "paste" && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <input
                        type="text"
                        value={pastedTitle}
                        onChange={(e) => setPastedTitle(e.target.value)}
                        placeholder="Note title (e.g. DBMS Indexing)"
                        className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                      <input
                        type="text"
                        value={subjectTag}
                        onChange={(e) => setSubjectTag(e.target.value)}
                        placeholder="Subject tag (optional)"
                        className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                      />
                    </div>
                    <textarea
                      rows={6}
                      value={pastedText}
                      onChange={(e) => setPastedText(e.target.value)}
                      placeholder="Paste lecture notes, textbook excerpts, or key definitions..."
                      className="w-full rounded-md border border-border bg-surface p-3 text-sm leading-relaxed text-ink focus:border-accent focus:outline-none"
                    />
                  </div>
                )}

                {tab === "library" && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs text-ink-muted">
                        Pre-indexed documents start revision sessions immediately.
                      </span>
                      <Button
                        variant="secondary"
                        onClick={() => {
                          setLibraryAddOpen((v) => !v);
                          setLibraryNotice(null);
                        }}
                        className="px-3 py-1.5 text-xs"
                      >
                        {libraryAddOpen ? "Cancel" : "+ Add material"}
                      </Button>
                    </div>

                    {libraryNotice && (
                      <div className="rounded-md border border-sky-500/35 bg-sky-500/15 px-3.5 py-2 text-xs text-sky-200">
                        {libraryNotice}
                      </div>
                    )}

                    {libraryAddOpen && (
                      <div className="space-y-3 rounded-md border border-border bg-inset/70 p-3.5">
                        <div className="text-xs font-medium text-ink">
                          Pre-index a file into your library
                        </div>
                        <input
                          type="file"
                          accept=".pdf,.txt,.md,.docx"
                          onChange={(e) => setLibraryFile(e.target.files?.[0] ?? null)}
                          className="block w-full text-xs text-ink-muted file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-ink hover:file:bg-inset cursor-pointer"
                        />
                        <div className="flex flex-col gap-2 sm:flex-row">
                          <input
                            type="text"
                            value={librarySubject}
                            onChange={(e) => setLibrarySubject(e.target.value)}
                            placeholder="Subject tag (optional)"
                            className="w-full rounded-md border border-border bg-surface px-3 py-1.5 text-xs text-ink focus:border-accent focus:outline-none"
                          />
                          <Button
                            onClick={() => void handleAddToLibrary()}
                            disabled={!libraryFile || libraryUploading}
                            className="shrink-0 px-3.5 py-1.5 text-xs"
                          >
                            {libraryUploading ? "Indexing..." : "Index & save"}
                          </Button>
                        </div>
                        {libraryUploading && (
                          <p className="text-xs text-ink-muted">
                            Extracting pages, chunking, and computing local embeddings. Large PDFs may take 10–25 seconds.
                          </p>
                        )}
                      </div>
                    )}

                    {library.length === 0 ? (
                      <div className="rounded-md border border-dashed border-border bg-inset/50 px-4 py-6 text-center text-sm text-ink-muted">
                        No indexed documents yet. Click <span className="font-medium text-ink">+ Add material</span> above or upload a file to build your library.
                      </div>
                    ) : (
                      <ul className="divide-y divide-border rounded-md border border-border bg-surface">
                        {library.map((doc) => {
                          const checked = selectedDocIds.includes(doc.document_id);
                          return (
                            <li
                              key={doc.document_id}
                              className={`flex items-center justify-between gap-3 px-3.5 py-2.5 text-sm transition-colors ${
                                checked ? "bg-accent-soft/60" : "hover:bg-inset/60"
                              }`}
                            >
                              <label className="flex min-w-0 flex-1 items-center gap-3 cursor-pointer">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() => toggleDocSelection(doc.document_id)}
                                  className="h-4 w-4 shrink-0 accent-accent"
                                />
                                <div className="min-w-0">
                                  <div className="truncate font-medium text-ink">{doc.source_name}</div>
                                  <div className="truncate font-mono text-xs text-ink-muted">
                                    {doc.file_type.toUpperCase()} · {doc.page_count}p · {doc.chunk_count} chunks
                                    {doc.subject_tag ? ` · ${doc.subject_tag}` : ""}
                                    {doc.created_at ? ` · ${formatDateLabel(doc.created_at)}` : ""}
                                  </div>
                                </div>
                              </label>
                              <Button
                                variant="ghost"
                                onClick={() => void handleDeleteDoc(doc.document_id)}
                                className="px-2 py-1 text-xs hover:text-status-incorrect"
                              >
                                Delete
                              </Button>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            </section>

            {/* Step 2: Assessment Mode & Scope */}
            <section className="card-surface rounded-lg p-4 space-y-4" aria-label="Assessment setup">
              <div className="border-b border-border pb-2.5">
                <h2 className="text-lg font-semibold text-ink">2. Assessment setup</h2>
              </div>

              <div>
                <span className="block text-xs font-medium text-ink-muted mb-2">
                  Choose how you want to be tested
                </span>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {ASSESSMENT_MODES.map((item) => {
                    const active = mode === item.value;
                    return (
                      <button
                        key={item.value}
                        type="button"
                        onClick={() => setMode(item.value)}
                        className={`min-w-0 rounded-md border p-2.5 text-left transition-all cursor-pointer ${
                          active
                            ? "border-accent bg-accent-soft ring-1 ring-accent"
                            : "border-border bg-surface hover:border-zinc-500 hover:bg-inset/50"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-medium text-ink">
                            {item.title}
                          </span>
                          {active && <CheckIcon className="h-3.5 w-3.5 text-accent" />}
                        </div>
                        <p className="mt-1 text-xs leading-snug text-ink-muted">
                          {item.description}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <label htmlFor="session-topic" className="block text-xs font-medium text-ink">
                    Topic focus (optional)
                  </label>
                  <input
                    id="session-topic"
                    type="text"
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    placeholder="Leave blank to sample across the entire document"
                    className="mt-1.5 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <label htmlFor="session-count" className="block text-xs font-medium text-ink">
                    Questions (1–20)
                  </label>
                  <input
                    id="session-count"
                    type="number"
                    min={1}
                    max={20}
                    value={questionCount}
                    onChange={(e) => setQuestionCount(Number(e.target.value))}
                    className="mt-1.5 w-full rounded-md border border-border bg-surface px-3 py-2 font-mono text-sm text-ink focus:border-accent focus:outline-none"
                  />
                </div>
              </div>

              {/* Progressive Disclosure for Advanced Options */}
              <div className="border-t border-border pt-3.5">
                <button
                  type="button"
                  onClick={() => setShowAdvanced((v) => !v)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-muted hover:text-ink cursor-pointer"
                >
                  <ChevronIcon
                    className={`h-3.5 w-3.5 transition-transform ${
                      showAdvanced ? "rotate-180" : ""
                    }`}
                  />
                  Session &amp; ingestion options (page range, depth, strictness, timer)
                </button>

                {showAdvanced && (
                  <div className="mt-4 grid grid-cols-1 gap-3.5 rounded-md border border-border bg-inset/60 p-4 text-sm sm:grid-cols-3">
                    <div>
                      <label className="block text-xs font-medium text-ink">Depth focus</label>
                      <select
                        value={depthFocus}
                        onChange={(e) => setDepthFocus(e.target.value as DepthFocus)}
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      >
                        <option value="mixed">Mixed</option>
                        <option value="conceptual">Conceptual</option>
                        <option value="application">Application</option>
                        <option value="comparison">Comparison</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">Difficulty</label>
                      <select
                        value={difficulty}
                        onChange={(e) => setDifficulty(e.target.value as DifficultyLevel)}
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      >
                        <option value="mixed">Mixed</option>
                        <option value="easy">Easy</option>
                        <option value="medium">Medium</option>
                        <option value="hard">Hard</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">Grading strictness</label>
                      <select
                        value={strictness}
                        onChange={(e) => setStrictness(e.target.value as GradingStrictness)}
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      >
                        <option value="standard">Standard</option>
                        <option value="lenient">Lenient</option>
                        <option value="interview_strict">Interview strict</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">Start page</label>
                      <input
                        type="number"
                        min={1}
                        value={startPage}
                        onChange={(e) => setStartPage(e.target.value)}
                        placeholder="All"
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">End page</label>
                      <input
                        type="number"
                        min={1}
                        value={endPage}
                        onChange={(e) => setEndPage(e.target.value)}
                        placeholder="All"
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">
                        Timer / question (sec)
                      </label>
                      <input
                        type="number"
                        min={15}
                        max={600}
                        value={timedSeconds}
                        onChange={(e) => setTimedSeconds(e.target.value)}
                        placeholder="Untimed"
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">Chunk size</label>
                      <input
                        type="number"
                        min={200}
                        max={4000}
                        value={chunkSize}
                        onChange={(e) => setChunkSize(e.target.value)}
                        placeholder="1000"
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-ink">Chunk overlap</label>
                      <input
                        type="number"
                        min={0}
                        max={1000}
                        value={chunkOverlap}
                        onChange={(e) => setChunkOverlap(e.target.value)}
                        placeholder="150"
                        className="mt-1 w-full rounded-md border border-border bg-surface px-2.5 py-1.5 text-sm"
                      />
                    </div>

                    <div className="flex flex-col justify-center gap-2 pt-2">
                      <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
                        <input
                          type="checkbox"
                          checked={allowHints}
                          onChange={(e) => setAllowHints(e.target.checked)}
                          className="h-4 w-4 accent-accent"
                        />
                        Allow opt-in hints
                      </label>
                      <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
                        <input
                          type="checkbox"
                          checked={requireConfidence}
                          onChange={(e) => setRequireConfidence(e.target.checked)}
                          className="h-4 w-4 accent-accent"
                        />
                        Ask confidence rating (1–5)
                      </label>
                    </div>
                  </div>
                )}
              </div>
            </section>

            <div className="flex flex-wrap items-center justify-between gap-4">
              <Button type="submit" disabled={submitting} className="px-6 py-2.5 text-sm">
                {submitting ? statusStep ?? "Preparing session..." : "Start revision"}
              </Button>
              <span className="text-xs text-ink-muted">
                Selected text and answers are sent to your configured model provider.
              </span>
            </div>
          </form>

          {/* Supporting Context Rail (Real Backend Data Only) */}
          <aside className="min-w-0 space-y-5 lg:col-span-4">
            <div className="card-surface rounded-lg p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-ink">Due for review</h2>
                {dueItems.length > 0 && (
                  <span className="rounded bg-accent-soft px-2 py-0.5 font-mono text-xs font-medium text-accent">
                    {dueItems.length} due
                  </span>
                )}
              </div>

              {loadingSide ? (
                <p className="mt-3 text-xs text-ink-muted">Checking schedule...</p>
              ) : dueItems.length === 0 ? (
                <p className="mt-2.5 text-xs leading-relaxed text-ink-muted">
                  No concepts are overdue right now. Complete a session to build your spaced-repetition queue.
                </p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  <ul className="space-y-2">
                    {dueItems.slice(0, 4).map((item) => (
                      <li
                        key={item.concept_id}
                        className="flex items-center justify-between gap-2 text-xs"
                      >
                        <span className="truncate font-medium text-ink">{item.topic}</span>
                        <StatusBadge
                          status={item.misconception_flag ? "misconception" : item.mastery_state}
                        />
                      </li>
                    ))}
                  </ul>
                  <Button
                    variant="secondary"
                    onClick={() => navigate("/revisions")}
                    className="w-full text-xs"
                  >
                    Open Revision Hub
                  </Button>
                </div>
              )}
            </div>

            <div className="card-surface rounded-lg p-5">
              <h2 className="text-base font-semibold text-ink">Recent documents</h2>
              {library.length === 0 ? (
                <p className="mt-2.5 text-xs leading-relaxed text-ink-muted">
                  Uploaded PDFs, text files, and pasted notes appear here for quick reuse.
                </p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {library.slice(0, 4).map((doc) => (
                    <li key={doc.document_id}>
                      <button
                        type="button"
                        onClick={() => {
                          setTab("library");
                          setSelectedDocIds([doc.document_id]);
                        }}
                        className="flex w-full min-w-0 items-center justify-between gap-2 rounded-md border border-border bg-inset/50 px-3 py-2 text-left text-xs transition-colors hover:border-accent-border hover:bg-accent-soft/40 cursor-pointer"
                      >
                        <span className="min-w-0 truncate font-medium text-ink">{doc.source_name}</span>
                        <span className="shrink-0 font-mono text-ink-muted">
                          {doc.page_count}p
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-lg border border-border bg-inset/70 p-4 text-xs leading-relaxed text-ink-muted">
              <div className="font-medium text-ink">Diagnostic workflow</div>
              <ul className="mt-2 space-y-1.5">
                <li>1. Answer unaided before seeing the rubric.</li>
                <li>2. Review missing points vs. misconceptions.</li>
                <li>3. Retry missed concepts with unseen questions.</li>
              </ul>
            </div>
          </aside>
        </div>
      </div>

      {submitting && (
        <div
          role="status"
          aria-live="polite"
          className="fixed inset-0 z-50 flex items-center justify-center bg-paper/90 px-4"
        >
          <div className="card-surface w-full max-w-md rounded-lg p-6 text-center">
            <div
              className="mx-auto h-7 w-7 animate-spin rounded-full border-2 border-border border-t-accent"
              aria-hidden="true"
            />
            <h2 className="mt-4 text-lg font-semibold text-ink">
              {statusStep ?? "Preparing your revision session..."}
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-ink-muted">
              {statusDetail ?? "This may take a moment depending on document size."}
            </p>
          </div>
        </div>
      )}
    </AppShell>
  );
}
