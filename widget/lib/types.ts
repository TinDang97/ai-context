// TypeScript interfaces mirroring fastapi/services/assist_schemas.py exactly

export interface ContextCardResponse {
  name: string;
  channel_history: Array<{ channel: string; conversation_id: number; timestamp: string }>;
  inferred_tier: string; // "VIP" | "Returning" | "New"
  past_issue_summary: string;
}

export interface SentimentResult {
  label: "positive" | "neutral" | "negative" | "frustrated";
  intensity: number; // 0.0–1.0
  trend: "escalating" | "stable" | "improving";
}

export interface SuggestedResponse {
  text: string;
  tone: "empathetic" | "professional" | "casual";
  confidence: number; // 0.0–1.0
}

export interface NextBestAction {
  action: string;
  reason: string;
  priority: "high" | "medium" | "low";
}

export interface AssistResponse {
  sentiment: SentimentResult;
  suggested_responses: [SuggestedResponse, SuggestedResponse, SuggestedResponse]; // exactly 3
  next_best_actions: NextBestAction[]; // 1-3
  conversation_summary: string[]; // 3-5
}

export type AssistStatus = "idle" | "connecting" | "live" | "stale" | "degraded";

export interface AssistState {
  conversationId: string | null;
  contextCard: ContextCardResponse | null;
  assistData: AssistResponse | null;
  status: AssistStatus;
  lastUpdated: number | null;
}

// Discriminated union for reducer actions
export type AssistAction =
  | { type: "SET_CONVERSATION"; payload: string }
  | { type: "SET_CONTEXT_CARD"; payload: ContextCardResponse }
  | { type: "ASSIST_UPDATE"; payload: AssistResponse }
  | { type: "ASSIST_ERROR"; payload: string } // server-sent error message
  | { type: "SSE_ERROR" }
  | { type: "SSE_CLOSED" }
  | { type: "STARTUP_TIMEOUT" }
  | { type: "RESET" };

export interface ConversationSummaryItem {
  conversation_id: string;
  contact_name: string;
  channel: string;
  sentiment_label: string | null;
  sentiment_trend: "escalating" | "stable" | "improving" | null;
  last_message_preview: string;
  last_activity: string;
}

export interface VolumePoint {
  date: string;
  chat: number;
  email: number;
  voice: number;
  other: number;
}

export interface SentimentPoint {
  date: string;
  positive: number;
  neutral: number;
  negative: number;
  frustrated: number;
}

export interface AnalyticsData {
  range: "7d" | "30d";
  volume: VolumePoint[];
  sentiment: SentimentPoint[];
}

export interface ContactInfo {
  name: string;
  email: string | null;
}

export interface MessageItem {
  role: string;
  content: string;
  timestamp: string;
}

export interface ConversationAnalysis {
  final_sentiment: string | null;
  sentiment_intensity: number | null;
  sentiment_trend: string | null;
  conversation_summary: string[];
  issue_category: string | null;
  intent: string | null;
  key_facts: string[];
}

export interface ConversationDetail {
  conversation_id: string;
  contact: ContactInfo;
  channel: string;
  started_at: string;
  message_count: number;
  messages: MessageItem[];
  analysis: ConversationAnalysis;
}

export interface EscalationItem {
  conversation_id: string;
  contact_name: string;
  channel: string;
  sentiment_label: string;
  sentiment_intensity: number;
  sentiment_trend: string;
}

export interface EscalationsData {
  escalations: EscalationItem[];
}

export interface KpiSummary {
  total_today: number;
  frustrated_count: number;
  negative_or_frustrated_count: number;
}

export interface TopIssue {
  issue_category: string;
  frequency: number;
}

export interface SummaryData {
  kpi: KpiSummary;
  top_issues: TopIssue[];
}
