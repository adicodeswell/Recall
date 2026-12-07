import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

const VARIANT_CLASSES: Record<Variant, string> = {
  primary:
    "bg-accent text-white shadow-xs hover:bg-accent-hover active:translate-y-px disabled:bg-zinc-700 disabled:text-zinc-400 disabled:shadow-none",
  secondary:
    "bg-inset text-ink border border-border shadow-xs hover:bg-zinc-700/60 hover:border-zinc-500 disabled:opacity-50",
  ghost:
    "text-ink-muted hover:text-ink hover:bg-inset disabled:opacity-50",
  danger:
    "bg-surface text-status-incorrect border border-red-500/30 hover:bg-red-500/10 disabled:opacity-50",
};

export function Button({
  variant = "primary",
  className = "",
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent cursor-pointer disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${className}`}
      {...props}
    />
  );
}
