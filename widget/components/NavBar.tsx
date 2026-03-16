"use client";

import { useRouter, usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

export function NavBar() {
  const router = useRouter();
  const pathname = usePathname();
  const isManager = pathname.startsWith("/dashboard/manager");

  return (
    <header className="h-14 border-b border-border bg-card/80 backdrop-blur-sm flex items-center justify-between px-4 shrink-0">
      <span className="text-base font-semibold tracking-tight">AI Context</span>
      <div
        role="tablist"
        className="bg-muted rounded-lg p-0.5 flex items-center gap-0.5"
      >
        <button
          role="tab"
          aria-selected={!isManager}
          onClick={() => router.push("/dashboard")}
          className={cn(
            "px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-150",
            !isManager
              ? "bg-card text-foreground shadow-sm ring-1 ring-border"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          Agent
        </button>
        <button
          role="tab"
          aria-selected={isManager}
          onClick={() => router.push("/dashboard/manager")}
          className={cn(
            "px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-150",
            isManager
              ? "bg-card text-foreground shadow-sm ring-1 ring-border"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          Manager
        </button>
      </div>
    </header>
  );
}
