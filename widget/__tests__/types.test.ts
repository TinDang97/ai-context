import { describe, it, expect } from "vitest";
import type {
  ContextCardResponse,
  SentimentResult,
  SuggestedResponse,
  NextBestAction,
  AssistResponse,
  AssistState,
} from "@/lib/types";

describe("types.ts exports", () => {
  it("ContextCardResponse has correct shape", () => {
    const contextCard: ContextCardResponse = {
      name: "John Doe",
      channel_history: [
        { channel: "email", conversation_id: 123, timestamp: "2024-01-01T00:00:00Z" },
      ],
      inferred_tier: "VIP",
      past_issue_summary: "Previous billing issue",
    };
    expect(contextCard.name).toBe("John Doe");
    expect(contextCard.channel_history[0].channel).toBe("email");
    expect(contextCard.inferred_tier).toBe("VIP");
    expect(contextCard.past_issue_summary).toBe("Previous billing issue");
  });

  it("SentimentResult has correct shape", () => {
    const sentiment: SentimentResult = {
      label: "positive",
      intensity: 0.8,
      trend: "stable",
    };
    expect(sentiment.label).toBe("positive");
    expect(sentiment.intensity).toBe(0.8);
    expect(sentiment.trend).toBe("stable");
  });

  it("SuggestedResponse has correct shape", () => {
    const suggestion: SuggestedResponse = {
      text: "I understand your concern",
      tone: "empathetic",
      confidence: 0.95,
    };
    expect(suggestion.text).toBe("I understand your concern");
    expect(suggestion.tone).toBe("empathetic");
    expect(suggestion.confidence).toBe(0.95);
  });

  it("NextBestAction has correct shape", () => {
    const action: NextBestAction = {
      action: "Escalate to supervisor",
      reason: "Customer frustrated",
      priority: "high",
    };
    expect(action.action).toBe("Escalate to supervisor");
    expect(action.reason).toBe("Customer frustrated");
    expect(action.priority).toBe("high");
  });

  it("AssistResponse has correct shape with exactly 3 suggested_responses", () => {
    const assistResponse: AssistResponse = {
      sentiment: { label: "neutral", intensity: 0.5, trend: "stable" },
      suggested_responses: [
        { text: "Response 1", tone: "empathetic", confidence: 0.9 },
        { text: "Response 2", tone: "professional", confidence: 0.85 },
        { text: "Response 3", tone: "casual", confidence: 0.8 },
      ],
      next_best_actions: [
        { action: "Check order", reason: "Customer asked", priority: "high" },
      ],
      conversation_summary: ["Issue about billing", "Customer is VIP"],
    };
    expect(assistResponse.sentiment.label).toBe("neutral");
    expect(assistResponse.suggested_responses).toHaveLength(3);
    expect(assistResponse.next_best_actions).toHaveLength(1);
    expect(assistResponse.conversation_summary).toHaveLength(2);
  });

  it("AssistState has all required fields", () => {
    const state: AssistState = {
      conversationId: null,
      contextCard: null,
      assistData: null,
      status: "idle",
      lastUpdated: null,
    };
    expect(state.conversationId).toBeNull();
    expect(state.contextCard).toBeNull();
    expect(state.assistData).toBeNull();
    expect(state.status).toBe("idle");
    expect(state.lastUpdated).toBeNull();
  });

  it("AssistState accepts all valid status values", () => {
    const statuses = ["idle", "connecting", "live", "stale", "degraded"] as const;
    for (const status of statuses) {
      const state: AssistState = {
        conversationId: null,
        contextCard: null,
        assistData: null,
        status,
        lastUpdated: null,
      };
      expect(state.status).toBe(status);
    }
  });
});
