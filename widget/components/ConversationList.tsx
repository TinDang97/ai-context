"use client";

import { useConversationList } from "@/hooks/useConversationList";
import { ConversationItem } from "@/components/ConversationItem";
import { Badge } from "@/components/ui/badge";

interface ConversationListProps {
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function ConversationList({ selectedId, onSelect }: ConversationListProps) {
  const { conversations, loading } = useConversationList();

  if (loading && conversations.length === 0) {
    return (
      <div className="w-80 h-full border-r border-border bg-card flex items-center justify-center shrink-0">
        <div className="h-6 w-6 rounded-full border-2 border-primary border-t-transparent animate-spin" />
      </div>
    );
  }

  if (conversations.length === 0) {
    return (
      <div className="w-80 h-full border-r border-border bg-card flex items-center justify-center shrink-0">
        <p className="text-sm text-muted-foreground">No active conversations</p>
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
          <ConversationItem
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
