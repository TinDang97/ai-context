"use client";

import { MessageCircle, Mail, Phone } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ConversationSummaryItem } from "@/lib/types";

interface ConversationItemProps {
  item: ConversationSummaryItem;
  selected: boolean;
  onClick: () => void;
}

function ChannelIcon({ channel }: { channel: string }) {
  const normalized = channel.toLowerCase();
  if (normalized === "email") {
    return <Mail className="h-4 w-4 shrink-0" />;
  }
  if (normalized === "phone" || normalized === "voice") {
    return <Phone className="h-4 w-4 shrink-0" />;
  }
  return <MessageCircle className="h-4 w-4 shrink-0" />;
}

function SentimentDot({ label }: { label: string | null }) {
  const colorClass =
    label === "positive"
      ? "bg-green-500"
      : label === "neutral"
      ? "bg-yellow-500"
      : label === "negative" || label === "frustrated"
      ? "bg-red-500"
      : "bg-gray-400";

  return (
    <span
      className={cn("inline-block h-2 w-2 rounded-full shrink-0", colorClass)}
      aria-label={label ?? "unknown sentiment"}
    />
  );
}

export function ConversationItem({ item, selected, onClick }: ConversationItemProps) {
  return (
    <button
      role="button"
      aria-selected={selected}
      onClick={onClick}
      className={cn(
        "w-full text-left px-3 py-3 flex flex-col gap-1 border-b border-border transition-colors",
        selected ? "bg-accent" : "hover:bg-muted"
      )}
    >
      <div className="flex items-center gap-2">
        <ChannelIcon channel={item.channel} />
        <span className="font-semibold text-sm flex-1 truncate">{item.contact_name}</span>
        <SentimentDot label={item.sentiment_label} />
      </div>
      <p className="text-xs text-muted-foreground truncate pl-6">{item.last_message_preview}</p>
      {item.last_activity && (
        <p className="text-xs text-muted-foreground pl-6">
          {new Date(item.last_activity).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
        </p>
      )}
    </button>
  );
}
