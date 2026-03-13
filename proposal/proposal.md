---
marp: true
theme: gaia
paginate: true
size: 16:9
header: "AI Context — Customer Intelligence Platform"
footer: "Confidential — March 2026"
---

<!-- _class: lead -->
<!-- _paginate: false -->
<!-- _header: "" -->
<!-- _footer: "" -->

# AI Context
### Customer Intelligence Platform
#### Proposal — March 2026

---

<!-- _class: invert -->

## Agenda

- The Opportunity
- Solution & Features
- Architecture
- Implementation Roadmap
- Investment & Cost

---

<!-- _class: default -->

## The Opportunity

Support agents today juggle multiple tabs — CRM, chat history, notes — while a customer waits. Real-time context is missing at the moment it matters most.

- **Repeat questions erode trust** — agents ask what the customer already told a colleague
- **Handle time inflates** — agents spend the first 60–90 seconds of every call reconstructing context
- **Satisfaction drops** — customers feel unknown; agents feel unsupported
- **Data stays siloed** — CRM records lag by hours or days after the conversation ends
- **No AI leverage** — teams pay per-seat SaaS rates without owning their own intelligence layer

AI Context closes this gap: one panel in Chatwoot, instant intelligence, zero context switching.

---

<!-- _class: default -->

## Solution Overview

> An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — without leaving Chatwoot.

**Four capabilities, one panel:**

- **Real-time context cards** — customer history, sentiment trend, and key facts surface as the conversation opens
- **AI-suggested responses** — Claude-powered next-action prompts drafted from full conversation history
- **Live sentiment tracking** — per-message sentiment updates streamed via SSE to the agent widget
- **Automated CRM enrichment** — conversation outcomes written back to Twenty CRM without agent effort

**Built on open-source, self-hosted infrastructure.** Chatwoot, Langflow, FastAPI, PostgreSQL, Redis — all running on a single Hetzner VPS. No vendor lock-in. Customer data never leaves your infrastructure.

---

<!-- _class: default -->

## Business Value

- **Reduced average handle time** — context is available the moment a conversation opens; no tab switching, no re-reading history
- **Improved first-contact resolution** — AI-suggested responses and action prompts guide agents to the right answer faster
- **Zero per-seat AI licensing** — ~$27–68/mo total cost for a 10-agent team vs. $290–1,150/mo for SaaS alternatives
- **Full data sovereignty** — self-hosted stack; no customer conversation data sent to third-party SaaS platforms

| | AI Context | Typical SaaS (10 agents) |
|---|---|---|
| Monthly cost | ~$27–68 | $290–1,150 |
| AI included | Pay-per-use | Bundled (locked) |
| Data leaves infra | Never | Always |
| Per-seat limit | None | Billed per agent |

---

<!-- _class: lead invert -->

# For Business Stakeholders

---

<!-- _class: default -->

## Total Cost of Ownership

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Monthly Cost Model

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## SaaS Comparison

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Licensing

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## ROI Summary

[Content placeholder — filled in Plan 02]

---

<!-- _class: lead invert -->

# For Technical Stakeholders

---

<!-- _class: default -->

## Architecture Overview

![w:900px](img/architecture.svg)

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Data Flow

![w:900px](img/data-flow.svg)

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Technology Stack

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Ingestion Pipeline

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Agent Assist Pipeline

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## CRM Enrichment

[Content placeholder — filled in Plan 02]

---

<!-- _class: lead invert -->

# Implementation Roadmap

---

<!-- _class: default -->

## Timeline

![fit](img/gantt.svg)

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Phase Summaries

[Content placeholder — filled in Plan 02]

---

<!-- _class: default -->

## Risks & Mitigation

[Content placeholder — filled in Plan 02]

---

<!-- _class: lead invert -->

# Investment Summary

---

<!-- _class: default -->

## Next Steps

[Content placeholder — filled in Plan 02]

Review checkpoint: stakeholder approval required before Phase 7+ execution.
