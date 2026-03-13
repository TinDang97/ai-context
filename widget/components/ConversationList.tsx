"use client";

import { useConversationList } from "@/hooks/useConversationList";
import { ConversationItem } from "@/components/ConversationItem";

interface ConversationListProps {
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function ConversationList({ selectedId, onSelect }: ConversationListProps) {
  const { conversations, loading } = useConversationList();

  if (loading && conversations.length === 0) {
    return (
      <div className="w-80 h-full border-r border-border flex items-center justify-center">
        <div className="h-6 w-6 rounded-full border-2 border-primary border-t-transparent animate-spin" />
      </div>
    );
  }

  if (conversations.length === 0) {
    return (
      <div className="w-80 h-full border-r border-border flex items-center justify-center">
        <p className="text-sm text-muted-foreground">No active conversations</p>
      </div>
    );
  }

  return (
    <div className="w-80 h-full border-r border-border overflow-y-auto flex flex-col">
      {conversations.map((item) => (
        <ConversationItem
          key={item.conversation_id}
          item={item}
          selected={item.conversation_id === selectedId}
          onClick={() => onSelect(item.conversation_id)}
        />
      ))}
    </div>
  );
}
