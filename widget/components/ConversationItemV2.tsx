"use client";

import { MessageCircle, Mail, Phone, TrendingUp, Minus, TrendingDown } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ConversationSummaryItem } from "@/lib/types";

interface ConversationItemV2Props {
  item: ConversationSummaryItem;
  selected: boolean;
  onClick: () => void;
}

function ChannelIcon({ channel }: { channel: string }) {
  const normalized = channel.toLowerCase();
  if (normalized === "email") {
    return <Mail className="h-4 w-4 shrink-0 text-muted-foreground" />;
  }
  if (normalized === "phone" || normalized === "voice") {
    return <Phone className="h-4 w-4 shrink-0 text-muted-foreground" />;
  }
  return <MessageCircle className="h-4 w-4 shrink-0 text-muted-foreground" />;
}

function SentimentDot({ label }: { label: string | null }) {
  const colorClass =
    label === "positive"
      ? "bg-sentiment-positive"
      : label === "neutral"
      ? "bg-sentiment-neutral"
      : label === "negative"
      ? "bg-sentiment-negative"
      : label === "frustrated"
      ? "bg-sentiment-frustrated"
      : "bg-muted-foreground/40";

  return (
    <span
      className={cn("inline-block h-2 w-2 rounded-full shrink-0", colorClass)}
      aria-label={label ?? "unknown sentiment"}
    />
  );
}

function TrendChip({ trend }: { trend: ConversationSummaryItem["sentiment_trend"] }) {
  if (trend === "escalating") {
    return <TrendingUp data-testid="trend-escalating" className="h-3 w-3 shrink-0 text-destructive" />;
  }
  if (trend === "stable") {
    return <Minus data-testid="trend-stable" className="h-3 w-3 shrink-0 text-muted-foreground" />;
  }
  if (trend === "improving") {
    return <TrendingDown data-testid="trend-improving" className="h-3 w-3 shrink-0 text-sentiment-improving" />;
  }
  return null;
}

export function ConversationItemV2({ item, selected, onClick }: ConversationItemV2Props) {
  const preview = item.last_message_preview || "No messages yet";

  return (
    <button
      role="option"
      aria-selected={selected}
      onClick={onClick}
      className={cn(
        "w-full text-left px-3 py-2 flex items-start gap-2 transition-colors duration-100 border-l-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
        selected
          ? "bg-accent/50 border-l-primary"
          : "border-l-transparent hover:bg-accent/30"
      )}
    >
      <ChannelIcon channel={item.channel} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="font-medium text-sm flex-1 truncate">{item.contact_name}</span>
          {item.last_activity && (
            <span className="text-[11px] text-muted-foreground tabular-nums shrink-0">
              {new Date(item.last_activity).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </span>
          )}
          <SentimentDot label={item.sentiment_label} />
          <TrendChip trend={item.sentiment_trend} />
        </div>
        <p className="text-xs text-muted-foreground truncate mt-0.5">{preview}</p>
      </div>
    </button>
  );
}
