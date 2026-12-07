interface StatusBadgeProps {
  status: string;
  label?: string;
}

const STATUS_STYLES: Record<string, string> = {
  correct: "border-sky-500/35 bg-sky-500/15 text-sky-300",
  met: "border-sky-500/35 bg-sky-500/15 text-sky-300",
  demonstrated: "border-sky-500/35 bg-sky-500/15 text-sky-300",
  partial: "border-amber-500/35 bg-amber-500/15 text-amber-300",
  partially_demonstrated: "border-amber-500/35 bg-amber-500/15 text-amber-300",
  missing: "border-amber-500/35 bg-amber-500/15 text-amber-300",
  incorrect: "border-red-500/35 bg-red-500/15 text-red-300",
  contradicted: "border-red-500/35 bg-red-500/15 text-red-300",
  needs_review: "border-red-500/35 bg-red-500/15 text-red-300",
  misconception: "border-red-500/35 bg-red-500/15 text-red-300",
  skipped: "border-border bg-inset text-ink-muted",
  unclear: "border-border bg-inset text-ink-muted",
  untested: "border-border bg-inset text-ink-muted",
};

const STATUS_LABELS: Record<string, string> = {
  correct: "Correct",
  partial: "Partial",
  incorrect: "Incorrect",
  needs_review: "Needs review",
  skipped: "Skipped",
  met: "Met",
  missing: "Missing",
  contradicted: "Contradicted",
  unclear: "Unclear",
  demonstrated: "Demonstrated",
  partially_demonstrated: "Partially demonstrated",
  untested: "Untested",
  misconception: "Critical misconception",
};

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const key = status.toLowerCase();
  const style = STATUS_STYLES[key] ?? "border-border bg-inset text-ink";
  const text = label ?? STATUS_LABELS[key] ?? status;

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-xs font-medium ${style}`}
    >
      {text}
    </span>
  );
}
