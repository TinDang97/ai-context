"use client";

import { useAssistStream } from "@/hooks/useAssistStream";
import { AssistPanel } from "@/components/AssistPanel";

export default function Home() {
  const { refresh, ...state } = useAssistStream();
  return (
    <div className="h-screen overflow-hidden">
      <AssistPanel state={state} onRefresh={refresh} />
    </div>
  );
}
