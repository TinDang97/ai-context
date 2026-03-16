"use client";

import { MessageCircle } from "lucide-react";
import { useConversationList } from "@/hooks/useConversationList";
import { ConversationItemV2 } from "@/components/ConversationItemV2";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";

interface ConversationListProps {
  selectedId: string | null;
  onSelect: (id: string) => void;
}

function ConversationListSkeleton() {
  return (
    <>
      {Array.from({ length: 5 }).map((_, i) => (
        <div
          key={i}
          className="flex items-start gap-2 px-3 py-2 border-b border-border"
        >
          <Skeleton className="h-4 w-4 shrink-0 mt-0.5" />
          <div className="flex-1 min-w-0 space-y-1.5">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-3 w-full" />
          </div>
        </div>
      ))}
    </>
  );
}

export function ConversationList({ selectedId, onSelect }: ConversationListProps) {
  const { conversations, loading } = useConversationList();

  if (loading && conversations.length === 0) {
    return (
      <div className="w-80 h-full border-r border-border bg-card shrink-0">
        <ConversationListSkeleton />
      </div>
    );
  }

  if (conversations.length === 0) {
    return (
      <div className="w-80 h-full border-r border-border bg-card flex items-center justify-center shrink-0">
        <EmptyState
          icon={MessageCircle}
          title="No active conversations"
          description="Conversations will appear here when customers reach out"
        />
      </div>
    );
  }

  return (
    <div className="w-80 h-full border-r border-border bg-card flex flex-col shrink-0">
      <div className="px-4 py-2.5 border-b border-border flex items-center justify-between">
        <span className="text-sm font-semibold">Conversations</span>
        <Badge variant="secondary" className="text-[11px] tabular-nums">
          {conversations.length}
        </Badge>
      </div>
      <div className="flex-1 overflow-y-auto">
        {conversations.map((item) => (
          <ConversationItemV2
            key={item.conversation_id}
            item={item}
            selected={item.conversation_id === selectedId}
            onClick={() => onSelect(item.conversation_id)}
          />
        ))}
      </div>
    </div>
  );
}
