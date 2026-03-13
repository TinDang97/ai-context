import type {
  ContextCardResponse,
  SentimentResult,
  SuggestedResponse,
  NextBestAction,
} from "@/lib/types";

export const mockContextCard: ContextCardResponse = {
  name: "Sarah Chen",
  inferred_tier: "VIP",
  past_issue_summary:
    "Recurring billing disputes — two overcharge complaints in the past 6 months, both resolved with credits.",
  channel_history: [
    {
      channel: "chat",
      conversation_id: 4821,
      timestamp: "2026-02-28T14:30:00Z",
    },
    {
      channel: "email",
      conversation_id: 4603,
      timestamp: "2026-01-15T09:10:00Z",
    },
    {
      channel: "phone",
      conversation_id: 4401,
      timestamp: "2025-12-05T11:45:00Z",
    },
  ],
};

export const mockEmotionJourney: Array<SentimentResult & { messageIndex: number }> =
  [
    { messageIndex: 1, label: "neutral", intensity: 0.3, trend: "stable" },
    { messageIndex: 3, label: "negative", intensity: 0.55, trend: "escalating" },
    { messageIndex: 5, label: "frustrated", intensity: 0.8, trend: "escalating" },
    { messageIndex: 8, label: "negative", intensity: 0.5, trend: "improving" },
    { messageIndex: 11, label: "positive", intensity: 0.65, trend: "improving" },
  ];

export const mockSuggestedResponses: SuggestedResponse[] = [
  {
    text: "I completely understand how frustrating repeated billing issues must be, Sarah. Let me pull up your account and resolve this right now.",
    tone: "empathetic",
    confidence: 0.91,
  },
  {
    text: "I can see two prior billing adjustments on your account. I will investigate the current charge and provide a resolution within 24 hours.",
    tone: "professional",
    confidence: 0.85,
  },
  {
    text: "Hey Sarah, totally got it — that's annoying. Let me sort it out for you quickly.",
    tone: "casual",
    confidence: 0.72,
  },
];

export const mockNextBestActions: NextBestAction[] = [
  {
    action: "Apply billing credit",
    reason: "Customer has two prior unresolved overcharges on record.",
    priority: "high",
  },
  {
    action: "Escalate to billing team",
    reason: "Pattern suggests a systematic billing error beyond agent scope.",
    priority: "medium",
  },
  {
    action: "Send follow-up email summary",
    reason: "VIP customers expect written confirmation of resolutions.",
    priority: "low",
  },
];
