"use client";

import { useState } from "react";
import { useAssistStream } from "@/hooks/useAssistStream";
import { NavBar } from "@/components/NavBar";
import { ConversationList } from "@/components/ConversationList";
import { AssistPanel } from "@/components/AssistPanel";
import type { ViewMode } from "@/lib/types";

export default function DashboardPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<ViewMode>("agent");

  const assistState = useAssistStream(selectedId);

  return (
    <div className="flex flex-col h-screen">
      <NavBar view={view} onViewChange={setView} />
      <div className="flex flex-1 overflow-hidden">
        <ConversationList selectedId={selectedId} onSelect={setSelectedId} />
        <main className="flex-1 overflow-y-auto">
          {view === "agent" ? (
            <AssistPanel state={assistState} />
          ) : (
            <div className="flex items-center justify-center h-full">
              <p className="text-sm text-muted-foreground">
                Manager analytics — Phase 12
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
