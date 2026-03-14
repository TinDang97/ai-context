"use client";

import { cn } from "@/lib/utils";
import type { ViewMode } from "@/lib/types";

interface NavBarProps {
  view: ViewMode;
  onViewChange: (view: ViewMode) => void;
}

export function NavBar({ view, onViewChange }: NavBarProps) {
  return (
    <header className="h-14 border-b border-border bg-card/80 backdrop-blur-sm flex items-center justify-between px-4 shrink-0">
      <span className="text-base font-semibold tracking-tight">AI Context</span>
      <div
        role="tablist"
        className="bg-muted rounded-lg p-0.5 flex items-center gap-0.5"
      >
        {(["agent", "manager"] as const).map((mode) => (
          <button
            key={mode}
            role="tab"
            aria-selected={view === mode}
            onClick={() => onViewChange(mode)}
            className={cn(
              "px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-150",
              view === mode
                ? "bg-card text-foreground shadow-sm ring-1 ring-border"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            {mode.charAt(0).toUpperCase() + mode.slice(1)}
          </button>
        ))}
      </div>
    </header>
  );
}
