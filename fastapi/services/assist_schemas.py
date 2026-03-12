"""Pydantic models for the agent assist pipeline outputs.

All models are used as structured output format for Claude Sonnet 4.6 via
anthropic.messages.parse() and as API response models.
"""
from typing import Literal

from pydantic import BaseModel, Field


class SentimentResult(BaseModel):
    """Per-turn sentiment reading from Claude."""

    label: Literal["positive", "neutral", "negative", "frustrated"]
    intensity: float = Field(ge=0.0, le=1.0, description="Sentiment intensity, 0.0=mildest, 1.0=strongest")
    trend: Literal["escalating", "stable", "improving"]


class SuggestedResponse(BaseModel):
    """One of exactly 3 suggested agent replies Claude produces per turn."""

    text: str = Field(description="Suggested response text for the agent to send")
    tone: Literal["empathetic", "professional", "casual"]
    confidence: float = Field(ge=0.0, le=1.0, description="Claude's confidence in this suggestion")


class NextBestAction(BaseModel):
    """One of 1-3 recommended actions Claude suggests the agent take."""

    action: str = Field(description="Short action description, e.g. 'Offer refund'")
    reason: str = Field(description="Why this action is recommended given the conversation context")
    priority: Literal["high", "medium", "low"]


class AssistResponse(BaseModel):
    """Full structured output from one assist pipeline call.

    Claude returns exactly this shape via messages.parse(output_format=AssistResponse).
    """

    sentiment: SentimentResult
    suggested_responses: list[SuggestedResponse] = Field(
        min_length=3,
        max_length=3,
        description="Exactly 3 suggested responses",
    )
    next_best_actions: list[NextBestAction] = Field(
        min_length=1,
        max_length=3,
        description="1-3 next-best-action prompts",
    )
    conversation_summary: list[str] = Field(
        min_length=3,
        max_length=5,
        description="3-5 bullet points summarising the conversation arc so far",
    )


class ContextCardResponse(BaseModel):
    """REST response for GET /api/v1/assist/{conversation_id}/context.

    Assembled from CustomerProfile in PostgreSQL — no LLM call required.
    """

    name: str = Field(description="Customer display name")
    channel_history: list[dict] = Field(
        default_factory=list,
        description="List of previous channel interactions [{channel, conversation_id, timestamp}]",
    )
    inferred_tier: str = Field(description="VIP | Returning | New based on conversation heuristic")
    past_issue_summary: str = Field(description="Last 5 key_facts joined into a human-readable summary")
