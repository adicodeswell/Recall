import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ByokDrawer } from "./ByokDrawer";
import {
  BrandMark,
  KeyIcon,
  LogOutIcon,
  NewSessionIcon,
  RevisionClockIcon,
  SidebarToggleIcon,
} from "./ui/Icons";

const SIDEBAR_STORAGE_KEY = "recall_sidebar_collapsed";

interface AppShellProps {
  children: ReactNode;
  byokOpen?: boolean;
  onByokOpenChange?: (open: boolean) => void;
}

function RailTooltip({ label }: { label: string }) {
  return (
    <span
      role="tooltip"
      className="pointer-events-none absolute left-full z-40 ml-2.5 hidden whitespace-nowrap rounded-md border border-border bg-surface px-2.5 py-1 text-xs font-medium text-ink shadow-sm group-hover:block"
    >
      {label}
    </span>
  );
}

export function AppShell({
  children,
  byokOpen,
  onByokOpenChange,
}: AppShellProps) {
  const { user, byok, logout } = useAuth();
  const [internalOpen, setInternalOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<boolean>(
    () => localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true"
  );

  const drawerOpen = byokOpen ?? internalOpen;
  const setDrawerOpen = onByokOpenChange ?? setInternalOpen;

  function toggleSidebar() {
    setCollapsed((prev) => {
      const next = !prev;
      localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
      return next;
    });
  }

  // Support Ctrl+B / Cmd+B to toggle sidebar like modern editors.
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        toggleSidebar();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `group relative flex items-center gap-2.5 rounded-md text-sm font-medium transition-colors ${
      collapsed ? "h-10 w-10 justify-center mx-auto" : "px-2.5 py-2"
    } ${
      isActive
        ? "bg-surface text-accent border border-border shadow-xs"
        : "text-ink-muted hover:text-ink hover:bg-inset"
    }`;

  const userInitial = user?.name?.trim().charAt(0).toUpperCase() || "R";
  const quotaLabel = byok
    ? `BYOK: ${byok.provider}`
    : `Demo: ${user?.demo_calls_remaining ?? 0}/${user?.free_tier_daily_limit ?? 10} left`;
  const lowQuota = !byok && (user?.demo_calls_remaining ?? 0) <= 2;

  return (
    <div className="flex min-h-screen w-full flex-col overflow-x-clip bg-paper md:h-screen md:flex-row md:overflow-hidden">
      {/* Desktop Fixed-Height Collapsible Sidebar */}
      <aside
        className={`hidden shrink-0 flex-col justify-between border-r border-border bg-sidebar transition-all duration-200 md:flex md:h-full ${
          collapsed ? "w-16 p-2.5" : "w-60 p-4"
        }`}
      >
        <div>
          <div
            className={`flex items-center ${
              collapsed ? "justify-center" : "justify-between px-1"
            } py-1`}
          >
            {collapsed ? (
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label="Expand sidebar"
                aria-expanded={false}
                className="group relative flex h-9 w-9 items-center justify-center rounded-md bg-accent text-white transition-colors hover:bg-accent-hover cursor-pointer"
              >
                <BrandMark className="h-4 w-4 group-hover:hidden" />
                <SidebarToggleIcon className="hidden h-4 w-4 group-hover:block" />
                <RailTooltip label="Expand sidebar (Ctrl+B)" />
              </button>
            ) : (
              <>
                <NavLink to="/" className="flex items-center gap-2.5">
                  <span className="flex h-7 w-7 items-center justify-center rounded-md bg-accent text-white">
                    <BrandMark className="h-4 w-4" />
                  </span>
                  <span className="text-xl font-semibold tracking-tight text-ink">
                    Recall
                  </span>
                </NavLink>
                <button
                  type="button"
                  onClick={toggleSidebar}
                  title="Collapse sidebar (Ctrl+B)"
                  aria-label="Collapse sidebar"
                  aria-expanded={true}
                  className="flex h-8 w-8 items-center justify-center rounded-md text-ink-muted transition-colors hover:bg-inset hover:text-ink cursor-pointer"
                >
                  <SidebarToggleIcon className="h-4 w-4" />
                </button>
              </>
            )}
          </div>

          <nav className="mt-5 space-y-1.5" aria-label="Primary">
            <NavLink to="/" end className={navClass}>
              <NewSessionIcon className="h-4 w-4 shrink-0" />
              {collapsed ? (
                <RailTooltip label="Start Revision" />
              ) : (
                <span>Start Revision</span>
              )}
            </NavLink>
            <NavLink to="/revisions" className={navClass}>
              <RevisionClockIcon className="h-4 w-4 shrink-0" />
              {collapsed ? (
                <RailTooltip label="Revision Hub" />
              ) : (
                <span>Revision Hub</span>
              )}
            </NavLink>
          </nav>
        </div>

        <div className="space-y-3">
          {collapsed ? (
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Model & API Key"
              className="group relative mx-auto flex h-10 w-10 items-center justify-center rounded-md border border-border bg-surface text-ink transition-colors hover:border-accent-border hover:text-accent cursor-pointer"
            >
              <KeyIcon className="h-4 w-4" />
              <span
                className={`absolute right-1.5 top-1.5 h-2 w-2 rounded-full ${
                  byok ? "bg-accent" : lowQuota ? "bg-amber-400" : "bg-sky-400"
                }`}
              />
              <RailTooltip label={quotaLabel} />
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="w-full rounded-md border border-border bg-surface p-3 text-left transition-colors hover:border-accent-border cursor-pointer"
            >
              <div className="flex items-center justify-between text-xs font-medium text-ink">
                <span className="flex items-center gap-1.5">
                  <KeyIcon className="h-3.5 w-3.5 text-accent" />
                  {byok ? `BYOK: ${byok.provider}` : "Demo Quota"}
                </span>
                <span className="font-mono text-accent">Configure</span>
              </div>
              <div className="mt-1 font-mono text-xs text-ink-muted">
                {byok
                  ? byok.model || "Custom key active"
                  : `${user?.demo_calls_remaining ?? 0} of ${user?.free_tier_daily_limit ?? 10} left today`}
              </div>
            </button>
          )}

          {user && (
            <div
              className={`border-t border-border pt-3 ${
                collapsed
                  ? "flex flex-col items-center gap-2"
                  : "flex items-center justify-between px-1"
              }`}
            >
              {collapsed ? (
                <>
                  <div
                    className="group relative flex h-8 w-8 items-center justify-center rounded-full border border-border bg-inset font-mono text-xs font-medium text-ink"
                    tabIndex={0}
                  >
                    {userInitial}
                    <RailTooltip label={`${user.name} (${user.email})`} />
                  </div>
                  <button
                    type="button"
                    onClick={logout}
                    aria-label="Sign out"
                    className="group relative flex h-8 w-8 items-center justify-center rounded-md text-ink-muted transition-colors hover:bg-inset hover:text-ink cursor-pointer"
                  >
                    <LogOutIcon className="h-4 w-4" />
                    <RailTooltip label="Sign out" />
                  </button>
                </>
              ) : (
                <>
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium text-ink">
                      {user.name}
                    </div>
                    <div className="truncate text-xs text-ink-muted">
                      {user.email}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={logout}
                    title="Sign out"
                    aria-label="Sign out"
                    className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-ink-muted hover:bg-inset hover:text-ink cursor-pointer"
                  >
                    <LogOutIcon className="h-4 w-4" />
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </aside>

      {/* Mobile Header */}
      <header className="flex items-center justify-between border-b border-border bg-sidebar px-4 py-3 md:hidden">
        <NavLink to="/" className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-md bg-accent text-white">
            <BrandMark className="h-4 w-4" />
          </span>
          <span className="text-lg font-semibold tracking-tight text-ink">
            Recall
          </span>
        </NavLink>
        <nav className="flex items-center gap-2" aria-label="Mobile navigation">
          <NavLink
            to="/"
            end
            className={({ isActive }) =>
              `rounded px-2.5 py-1 text-xs font-medium ${
                isActive ? "bg-surface text-accent border border-border" : "text-ink-muted"
              }`
            }
          >
            Session
          </NavLink>
          <NavLink
            to="/revisions"
            className={({ isActive }) =>
              `rounded px-2.5 py-1 text-xs font-medium ${
                isActive ? "bg-surface text-accent border border-border" : "text-ink-muted"
              }`
            }
          >
            Hub
          </NavLink>
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="rounded border border-border bg-surface px-2 py-1 font-mono text-xs text-ink cursor-pointer"
          >
            {byok ? byok.provider : `${user?.demo_calls_remaining ?? 0}/${user?.free_tier_daily_limit ?? 10}`}
          </button>
          <button
            type="button"
            onClick={logout}
            aria-label="Sign out"
            className="flex h-7 w-7 items-center justify-center rounded text-ink-muted hover:text-ink cursor-pointer"
          >
            <LogOutIcon className="h-4 w-4" />
          </button>
        </nav>
      </header>

      <main className="min-w-0 flex-1 overflow-x-hidden md:overflow-y-auto">{children}</main>

      <ByokDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} />
    </div>
  );
}
