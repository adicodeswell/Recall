import { Button } from "./Button";

interface ErrorAlertProps {
  message: string;
  code?: string;
  actionLabel?: string;
  onAction?: () => void;
}

export function ErrorAlert({
  message,
  code,
  actionLabel,
  onAction,
}: ErrorAlertProps) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-2 rounded-md border border-red-500/35 bg-red-500/10 px-4 py-3 text-sm text-red-200 sm:flex-row sm:items-center sm:justify-between"
    >
      <div>
        {code && (
          <span className="mr-2 font-mono text-xs font-medium text-red-300">
            [{code}]
          </span>
        )}
        <span>{message}</span>
      </div>
      {actionLabel && onAction && (
        <Button variant="secondary" onClick={onAction} className="shrink-0">
          {actionLabel}
        </Button>
      )}
    </div>
  );
}
