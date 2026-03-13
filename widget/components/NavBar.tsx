"use client";

import { cn } from "@/lib/utils";
import type { ViewMode } from "@/lib/types";

interface NavBarProps {
  view: ViewMode;
  onViewChange: (view: ViewMode) => void;
}

export function NavBar({ view, onViewChange }: NavBarProps) {
  return (
    <header className="h-14 border-b border-border flex items-center justify-between px-4 shrink-0">
      <span className="text-lg font-semibold">AI Context Dashboard</span>
      <div className="flex items-center gap-1">
        <button
          aria-pressed={view === "agent"}
          onClick={() => onViewChange("agent")}
          className={cn(
            "px-4 py-1.5 rounded-md text-sm font-medium transition-colors",
            view === "agent"
              ? "bg-primary text-primary-foreground"
              : "border border-input hover:bg-muted"
          )}
        >
          Agent
        </button>
        <button
          aria-pressed={view === "manager"}
          onClick={() => onViewChange("manager")}
          className={cn(
            "px-4 py-1.5 rounded-md text-sm font-medium transition-colors",
            view === "manager"
              ? "bg-primary text-primary-foreground"
              : "border border-input hover:bg-muted"
          )}
        >
          Manager
        </button>
      </div>
    </header>
  );
}
