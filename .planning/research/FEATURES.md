# Feature Landscape

**Domain:** AI Customer Intelligence / Agent Assist Platform
**Project:** ai-context (self-hosted, Chatwoot-integrated)
**Researched:** 2026-03-08
**Overall confidence:** HIGH (primary sources: Intercom, Zendesk, Kustomer, Google Agent Assist docs; corroborated by multiple independent sources)

---

## Table Stakes

Features users expect. Missing = product feels incomplete or agents won't adopt.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Conversation Summary (on-demand)** | Every major platform (Intercom Copilot, Zendesk Copilot, Kustomer) offers this. Agents joining escalations rely on it. | Medium | LLM call over transcript. Latency is the challenge, not generation. |
| **Real-time Sentiment Indicator** | Zendesk triage, Kustomer IQ, Intercom Fin all surface per-message sentiment. Agents expect to see "customer is frustrated" without reading every message. | Medium | Rolling sentiment window per-message is table stakes. Aggregate trend is differentiating. |
| **Customer Context Card** | Kustomer's unified timeline, Zendesk's customer sidebar, Intercom's conversation details — all surface who the customer is at conversation start. | Medium | Requires a persistent profile store. The card is the read surface; profile building is the hard part. |
| **Suggested Reply (draft)** | Intercom Compose, Zendesk Suggested First Replies — agents expect AI-drafted responses they can edit. | Medium | One LLM call with conversation + KB context. Quality depends on prompt design. |
| **Webhook-based Conversation Ingestion** | Chatwoot provides webhook events for message.created, conversation.created etc. Any integration layer must consume these. | Low | Chatwoot's webhook API is stable and documented. This is plumbing. |
| **Omnichannel Coverage (chat + email + voice)** | Chatwoot natively handles chat and email. Voice requires a transcription pipeline before AI can process it. | High (voice) / Low (chat, email) | Voice is high complexity due to real-time streaming ASR + speaker diarization. Chat/email are straightforward text. |
| **Conversation Handoff Context Preservation** | When a conversation escalates or transfers, the receiving agent must not start from scratch. Summary + context card must persist. | Low-Medium | Solved by durable profile + summary generation triggered on transfer events. |
| **Agent Workspace Embedded Panel** | Agents will not context-switch to another tool. Assist must live inside Chatwoot as a sidebar widget or plugin panel. | Medium | Chatwoot supports custom integrations via iframe/embedded panels. Widget injection is feasible. |

---

## Differentiators

Features that set the product apart. Not universally expected but create meaningful competitive advantage — especially relevant for an open-source, self-hosted platform.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Action Recommendations (next best action)** | Salesforce Einstein NBA and Kustomer AI Agents for Reps surface this. "Issue a refund", "Escalate to billing", "Send tracking link" — structured actions the agent can trigger with one click. Proprietary platforms bury this behind expensive tiers. | High | Requires intent classification, action catalog definition, and agent confirmation flow. Not just text generation — must map intent to discrete, executable actions. |
| **Persistent Customer Intelligence Profile** | Kustomer's unified timeline is their core differentiation. A profile that builds from every conversation (not just the current one) — purchase patterns, escalation history, common issues, language preference, emotional patterns — is rare in open-source tooling. | High | Requires durable storage, profile merge logic across channels, and incremental update on each conversation. The profile is a living document, not a snapshot. |
| **Gemini Multimodal Ingestion (voice + text + audio sentiment)** | Intercom Fin 3 detects sentiment from audio tone (laughter, anger). Most OSS tooling doesn't touch audio-native sentiment. Gemini's native audio understanding means emotional signals come from the audio waveform, not just transcript words. | High | Requires Gemini Audio API integration, streaming audio pipeline, and fusion of audio-derived sentiment with text-derived sentiment. Complex but differentiated. |
| **Privacy-first / Data Sovereignty** | Proprietary platforms (Intercom, Zendesk) process customer conversations on their infrastructure. For regulated industries (healthcare, fintech, legal), self-hosted is the only viable option. This is the top differentiator for OSS. | Low (architectural decision, not a feature to build) | Must be enforced at architecture level: no external analytics calls, no LLM data retention, self-hosted vector store. Document explicitly. |
| **CRM Auto-enrichment from Conversations** | Most CRM enrichment tools (Claap, Affinity) target sales conversations. Enriching a support CRM automatically — extracting issue types, product areas, sentiment trends, resolution patterns — and writing them back without manual entry is rare in OSS tooling. | High | Requires entity extraction pipeline, CRM field mapping, idempotent write logic, and conflict resolution when records diverge across channels. |
| **Sentiment Trend Over Relationship Lifetime** | Individual conversation sentiment is table stakes. Tracking whether a customer's satisfaction trend is deteriorating across their last 10 interactions — and surfacing that to the agent before the conversation starts — is a genuine differentiator. | High | Requires time-series sentiment aggregation across profile history, not just current conversation. |
| **Langflow-orchestrated Pipeline (visual, auditable)** | Enterprise buyers increasingly want auditable, inspectable AI pipelines. Langflow's visual editor means the pipeline logic is not locked in code — support ops teams can adjust prompts, routing logic, and thresholds without engineering. | Medium | The value is operational, not technical. Selling point: "your team can tune the AI without a dev." |

---

## Anti-Features

Features to explicitly NOT build in v1. These create scope creep, architectural debt, or cannibalize focus.

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| **Autonomous AI Agent (fully self-resolving)** | Intercom Fin and Zendesk AI Agents operate autonomously. Building a self-resolving bot requires safety guardrails, escalation logic, RLHF loops, and trust architecture. This is a separate product surface. | Scope to agent-assist only. Assist humans; don't replace them. Phase 2+ if validated. |
| **Custom Reporting / Analytics Dashboard** | Kustomer's Data Explorer, Zendesk's reporting suite — these are multi-quarter projects. Dashboards without data maturity are noise. | Use Chatwoot's existing reporting. Export data; let the CRM handle aggregates. Post-MVP. |
| **Proprietary CRM Integrations (HubSpot, Salesforce)** | Already out of scope per PROJECT.md. These have complex auth flows, rate limits, field mapping quirks, and schema differences that multiply integration cost. | Open-source CRM only (Twenty CRM, SuiteCRM). Validate integration patterns first. |
| **Real-time Voice Streaming (sub-3s latency)** | Contact-center-grade real-time voice (Dialpad, Google Contact Center AI) requires WebRTC infrastructure, streaming ASR, and low-latency LLM chaining. This is a distinct engineering domain. | Transcribe completed voice calls or use batch-mode ASR. Real-time voice is post-MVP. |
| **Agent Performance Scoring / QA Module** | Zendesk QA, Observe.ai — automated quality scoring is a workforce management product. It requires evaluator models trained on domain-specific rubrics. | Out of scope. Not core to agent assist. Post-MVP if customer validated. |
| **Multi-tenant SaaS Architecture** | PROJECT.md is explicit: self-hosted only for v1. Multi-tenancy requires tenant isolation, billing, provisioning automation, and ops overhead. | Single-tenant deployment. Document how to run N isolated instances if needed. |
| **Video Call Ingestion** | Already deferred per PROJECT.md. AV sync, speaker diarization, video frame extraction — the complexity multiplies without proportional v1 value. | Deferred post-MVP. |
| **Custom LLM Fine-tuning Pipeline** | Fine-tuning Gemini or Claude requires labeled data, training infrastructure, eval loops. Way outside v1 scope for a support intelligence layer. | Use prompt engineering + RAG. Fine-tuning is a maturity-phase concern. |

---

## Feature Dependencies

```
Chatwoot Webhook Ingestion
  └─→ Conversation Transcript Store
        ├─→ Conversation Summary (requires transcript)
        ├─→ Sentiment Analysis (per message, requires transcript)
        │     └─→ Sentiment Trend Over Lifetime (requires profile history)
        └─→ Customer Context Profile (requires conversation history)
              ├─→ Context Card Display (read surface of profile)
              ├─→ CRM Auto-enrichment (write surface from profile)
              └─→ Action Recommendations (require intent + profile)

Voice Transcription Pipeline (Gemini Audio / Whisper)
  └─→ [all above] (voice = text after ASR)

Agent Panel (Chatwoot widget)
  └─→ Context Card Display
  └─→ Conversation Summary
  └─→ Suggested Reply
  └─→ Action Recommendations
  └─→ Sentiment Indicator
```

**Critical path:** Webhook ingestion → Transcript store → Profile building → Context card. Everything else is layered on top of the profile.

---

## MVP Recommendation

**Prioritize (Phase 1-2):**
1. Webhook ingestion from Chatwoot (chat + email, not voice yet)
2. Transcript → Customer context profile (persistent, Gemini extraction)
3. Context card display in Chatwoot panel (who is this customer, what's their history)
4. Conversation summary on-demand (catch-up on escalation handoffs)
5. Real-time sentiment indicator (per-message, rolling)

**Prioritize (Phase 3):**
6. Suggested reply (draft based on conversation + context)
7. Action recommendations (structured next-best-action from intent)
8. CRM enrichment (write extracted data back to open-source CRM)

**Defer post-MVP:**
- Voice transcription pipeline
- Sentiment trend over lifetime (requires profile maturity)
- Gemini audio-native sentiment (requires voice pipeline first)
- Real-time streaming voice assist

**Rationale:** The context card + summary combination is the "magic moment" — agents immediately see the value. Suggested replies and actions require the profile to be trustworthy first. CRM enrichment requires integration validation before automating writes.

---

## Platform-Specific Feature Comparison

| Feature | Intercom Copilot | Zendesk Copilot | Kustomer AI | This Project (Target) |
|---------|-----------------|-----------------|-------------|----------------------|
| Conversation Summary | Yes | Yes | Yes | Yes (Phase 1) |
| Suggested Reply | Yes (AI Compose) | Yes | Yes | Yes (Phase 3) |
| Sentiment Analysis | Yes (Fin 3) | Yes (triage) | Yes (IQ engine) | Yes (Phase 2) |
| Context Card / 360 Profile | Partial | Yes (sidebar) | Yes (timeline) | Yes (Phase 2, differentiator) |
| Action Recommendations | Via workflows | Yes (Auto Assist) | Yes (AI Agents) | Yes (Phase 3) |
| CRM Enrichment | Partial | Via integrations | Yes (native CRM) | Yes (Phase 3) |
| Voice Sentiment (audio-native) | Yes (Fin 3) | No | No | Phase 4+ |
| Self-hosted / Privacy-first | No | No | No | **Core differentiator** |
| Open source | No | No | No | **Core differentiator** |

---

## Sources

- [Intercom AI Features in Inbox](https://www.intercom.com/help/en/articles/6955446-ai-features-available-in-the-inbox) — HIGH confidence (official docs)
- [Intercom Fin 3 Announcement](https://www.intercom.com/blog/whats-new-with-fin-3/) — HIGH confidence (official blog)
- [Zendesk Copilot Getting Started](https://support.zendesk.com/hc/en-us/articles/5608652527386-Getting-started-with-AI-features-in-the-Zendesk-Copilot-add-on) — HIGH confidence (official docs)
- [Zendesk 2025 Recap](https://support.zendesk.com/hc/en-us/articles/10140103140122-2025-recap-What-s-new-in-Zendesk) — HIGH confidence (official docs)
- [Kustomer AI Features Overview](https://bestaicustomercarecentral.com/customer-support/kustomer-overview-features) — MEDIUM confidence (third-party analysis)
- [Salesforce Einstein Service Agent](https://www.salesforce.com/news/stories/einstein-service-agent-announcement/) — HIGH confidence (official announcement)
- [Google Agent Assist Voice Transcription](https://docs.cloud.google.com/agent-assist/docs/transcription) — HIGH confidence (official docs)
- [K2View Agent Assist Feature Analysis](https://www.k2view.com/blog/agent-assist/) — MEDIUM confidence (vendor blog, corroborates other sources)
- [Chatwoot AI Features & Limitations 2025](https://www.eesel.ai/blog/chatwoot-ai) — MEDIUM confidence (third-party analysis, consistent with Chatwoot's own docs)
- [AmplifAI Contact Center AI Platforms 2026](https://www.amplifai.com/blog/contact-center-ai-software-platforms) — MEDIUM confidence (industry roundup)
