# Phase 6: Project Proposal — Research

**Researched:** 2026-03-13
**Domain:** Marp CLI, Mermaid CLI (mmdc), presentation document authoring, cost estimation for self-hosted AI stacks
**Confidence:** HIGH (toolchain verified locally; pricing from official sources; Marp/Mermaid patterns from official docs and confirmed STATE.md decisions)

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PROP-01 | Single Marp Markdown source file (`proposal.md`) that renders as PDF and HTML slide deck | Marp CLI dual-export confirmed: `marp proposal.md --pdf -o proposal.pdf` and `marp proposal.md -o proposal.html` from same source |
| PROP-02 | Executive summary targeting C-level / business stakeholders (problem, solution, value) | "Opportunity" framing locked in STATE.md; 3-5 slides; ROI-first ordering per proposal best practices |
| PROP-03 | Feature overview covering all v1 capabilities across all audiences | Maps to INFRA + INGEST + ASSIST + WIDGET + CRM requirement groups from REQUIREMENTS.md |
| PROP-04 | Architecture overview with diagrams showing component relationships | Mermaid `.mmd` sources rendered to SVG via `mmdc`, embedded as Markdown image syntax for PDF reliability |
| PROP-05 | Implementation roadmap (Gantt-style) across 6 phases | Mermaid Gantt with `dateFormat X` (Unix offset from 0) — locked decision in STATE.md; axisFormat `Week %W` for display |
| PROP-06 | Ballpark cost estimates: dev time, infra, AI API, licensing | Verified current pricing: Anthropic $3/$15 per MTok, Gemini 2.5 Flash $0.30/$1.00 per MTok, Hetzner CX32 ~$7.50/mo |
| PROP-07 | Audience segmentation: customer (exec), technical (engineer), business (finance/ops) | Three distinct slide sections within single deck; class directive per slide for audience-targeted styling |
| PROP-08 | Human visual review checkpoint before execution — proposal approved before Phase 7+ | Final plan (06-04) ends with explicit review task; no automation past export |
</phase_requirements>

---

## Summary

Phase 6 produces a single `proposal/proposal.md` Marp source file that exports to both `proposal.pdf` and `proposal.html` via `marp-cli`. Mermaid diagrams (architecture, Gantt roadmap) are authored as `.mmd` files, pre-rendered to SVG via `mmdc`, and embedded using Markdown image syntax — this is the only approach that produces reliable PDF output without the `--html` flag or CDN dependencies.

The toolchain is partially pre-installed: `mmdc` (v11.12.0) is available globally via pnpm. `marp-cli` is not yet installed and must be added in Wave 0. All key authoring decisions are already locked in STATE.md from previous planning sessions: Gantt uses `dateFormat X` with offset 0, SVG embed uses Markdown `![]()` syntax, dual-export from single source, and "The Opportunity" framing for slide 3.

Cost estimates for the proposal are grounded in verified 2026 pricing: Anthropic Claude at $3/$15 per million tokens (input/output), Gemini 2.5 Flash at $0.30/$1.00 per million tokens, Hetzner CX32 at ~€6.80/month for the self-hosted VPS layer. All core software (Chatwoot, Langflow, Twenty CRM, FastAPI, Redis, PostgreSQL) is MIT/Apache 2.0 licensed — $0 licensing cost for v1.

**Primary recommendation:** Author `proposal/proposal.md` with 24 slides in four audience sections; pre-render all Mermaid diagrams to SVG before embedding; export PDF first (canonical), HTML second; conclude with an explicit human review checkpoint before any further phase execution.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| @marp-team/marp-cli | latest (≥3.4.0) | Converts `proposal.md` to PDF and HTML | Only CLI tool in Marp ecosystem; maintained by Marp team |
| @mermaid-js/mermaid-cli | 11.12.0 (already installed globally) | Renders `.mmd` diagram files to SVG | Already available on this machine; v11 is current stable |
| pnpm | already installed | Package management for marp-cli install | Project standard (CLAUDE.md) |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Puppeteer (bundled with marp-cli) | auto | Headless Chrome for PDF rendering | Automatically used by marp-cli; no separate install needed |
| Chromium/Chrome | system or bundled | PDF rendering engine for marp | marp-cli auto-detects; system Chrome works |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Pre-rendered SVG via mmdc | Mermaid CDN script + `--html` flag | CDN approach requires `--html` flag, creates XSS risk in PDF, less reliable for print |
| Marp built-in themes (default/gaia/uncover) | Custom CSS theme | Custom theme adds Wave 0 complexity; gaia theme is professional enough for proposal |

**Installation (Wave 0):**
```bash
pnpm add -g @marp-team/marp-cli
```

**Export commands:**
```bash
# PDF (canonical shareable artifact)
marp proposal/proposal.md --pdf --allow-local-files -o proposal/proposal.pdf

# HTML (interactive slide deck)
marp proposal/proposal.md --allow-local-files -o proposal/proposal.html
```

Note: `--allow-local-files` is required when embedding local SVG files referenced by path.

---

## Architecture Patterns

### Recommended Project Structure
```
proposal/
├── proposal.md          # Single Marp source (all 24 slides)
├── diagrams/
│   ├── architecture.mmd # System component diagram source
│   ├── gantt.mmd        # Roadmap Gantt source
│   ├── data-flow.mmd    # Ingestion → Extraction → Assist flow
│   └── stack.mmd        # Technology stack diagram (optional)
├── img/
│   ├── architecture.svg # Pre-rendered from architecture.mmd
│   ├── gantt.svg        # Pre-rendered from gantt.mmd
│   └── data-flow.svg    # Pre-rendered from data-flow.mmd
├── proposal.pdf         # Generated artifact
└── proposal.html        # Generated artifact
```

### Pattern 1: Marp Slide Skeleton
**What:** Front matter declares global theme and paginate; `---` separates slides; local directives set per-slide class
**When to use:** All slides in proposal.md

```markdown
---
marp: true
theme: gaia
paginate: true
---

<!-- _class: lead -->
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
```

**Key directives:**
- `<!-- _class: lead -->` — centered hero layout (underscore prefix = local, affects one slide only)
- `<!-- _class: invert -->` — dark background variant
- `<!-- _paginate: false -->` — suppress page number on title slide
- `backgroundColor: "#1a1a2e"` — per-slide background override
- `header:` / `footer:` — persistent header/footer text

### Pattern 2: SVG Diagram Embedding (PDF-safe)
**What:** Pre-render Mermaid to SVG with mmdc, embed using Markdown image syntax
**When to use:** All architecture and Gantt diagrams in proposal.md

```markdown
<!-- Render first: mmdc -i proposal/diagrams/architecture.mmd -o proposal/img/architecture.svg -->

![Architecture Overview](img/architecture.svg)
```

```bash
# Render all diagrams (run before marp export)
mmdc -i proposal/diagrams/architecture.mmd -o proposal/img/architecture.svg
mmdc -i proposal/diagrams/gantt.mmd -o proposal/img/gantt.svg
mmdc -i proposal/diagrams/data-flow.mmd -o proposal/img/data-flow.svg
```

Why Markdown `![]()` not HTML `<img>`: Marp converts `![]()` to `<img>` internally during rendering. Using raw `<img>` tags requires `--html` flag. Markdown syntax works without `--html` and produces reliable PDF output.

### Pattern 3: Mermaid Gantt with dateFormat X (Locked Decision)
**What:** Unix-offset Gantt with no calendar anchor — document stays accurate independent of project start date
**When to use:** Roadmap slide showing 6 phases

```
gantt
    dateFormat X
    axisFormat Week %W
    title Implementation Roadmap
    section Phase 1 — Infrastructure
    Docker Compose + Services    :done, p1a, 0, 2w
    Langflow hardening           :done, p1b, after p1a, 1w
    section Phase 2 — Ingestion
    Webhook receiver + dedup     :done, p2a, after p1b, 2w
    Gemini extraction pipeline   :done, p2b, after p2a, 2w
    section Phase 3 — Agent Assist
    Assist pipeline              :done, p3a, after p2b, 3w
    SSE streaming                :done, p3b, after p3a, 1w
    section Phase 4 — Widget
    Dashboard App widget         :active, p4a, after p3b, 3w
    section Phase 5 — CRM
    Twenty CRM enrichment        :p5a, after p4a, 2w
    section Phase 6 — Proposal
    Marp proposal document       :p6a, after p5a, 1w
```

Note: `dateFormat X` interprets values as Unix timestamps. Using `0`, `1w`, `2w` (week offsets) creates relative durations without pinning to a calendar date. `axisFormat Week %W` renders x-axis labels as week numbers.

### Pattern 4: Audience-Segmented Slides
**What:** Three distinct sections within single deck — business, technical, combined
**Structure:**
- Slides 1-2: Title + Agenda (all audiences)
- Slides 3-5: Executive Summary — The Opportunity, Solution Overview, Business Value (customer/exec)
- Slides 6: Section divider — "For Business Stakeholders"
- Slides 7-11: Business section — TCO comparison, cost model, ROI, licensing, SaaS alternatives
- Slides 12: Section divider — "For Technical Stakeholders"
- Slides 13-18: Technical section — Architecture, data flow, stack, ingestion, assist, CRM
- Slides 19: Section divider — "Implementation Roadmap"
- Slides 20-22: Roadmap — Gantt, phase summaries, risk/mitigation
- Slides 23: Section divider — "Investment Summary"
- Slides 24: Closing — next steps, review checkpoint

### Anti-Patterns to Avoid
- **CDN Mermaid in Marp:** Requires `--html` flag; diagrams fail to render in PDF export
- **Inline `<img>` tags without --html:** Raw HTML tags are stripped by Marp unless `--html` is explicitly enabled
- **Anchoring Gantt to calendar dates:** Makes document inaccurate as time passes; use `dateFormat X` with week offsets instead
- **Single export command for both PDF and HTML:** Run separate commands — Marp handles each format differently via Puppeteer vs. direct HTML output

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Slide layout and PDF rendering | Custom HTML/CSS + wkhtmltopdf | marp-cli | Marp handles responsive CSS, slide boundaries, page breaks, font embedding |
| Diagram-to-image conversion | Canvas API, Playwright screenshot, ImageMagick | mmdc (mermaid-cli) | mmdc handles Mermaid syntax parsing, SVG generation, and Puppeteer-based rendering |
| Presentation formatting | Raw HTML presentation | Marp Markdown directives | Marp's directive system handles paginate, header, footer, theming, class per slide |
| Cost table formatting | Complex LaTeX or HTML tables | Marp Markdown tables | GFM table syntax renders cleanly in Marp |

**Key insight:** Marp + mmdc covers the entire authoring-to-export pipeline. No additional presentation tooling is needed.

---

## Common Pitfalls

### Pitfall 1: Local File Path Resolution in PDF Export
**What goes wrong:** `marp proposal.md --pdf` fails to load local SVG files referenced in Markdown image syntax — PDF has broken images
**Why it happens:** Puppeteer's security model blocks local file access by default
**How to avoid:** Always pass `--allow-local-files` flag for PDF export when embedding local images
**Warning signs:** Empty image placeholders in PDF; no error in terminal (silent failure)

### Pitfall 2: mmdc Puppeteer Build Failure (Confirmed in STATE.md)
**What goes wrong:** `pnpm add -g @mermaid-js/mermaid-cli` may show Puppeteer build script blocked errors
**Why it happens:** pnpm security policy blocks postinstall scripts that download Chromium binaries
**How to avoid:** STATE.md confirms binary is functional despite build script errors — run `mmdc --version` to verify. No fallback to mermaid.live needed.
**Warning signs:** `EACCES` or `Puppeteer failed to download` during install — check `mmdc --version` before assuming broken

### Pitfall 3: SVG Sizing in Marp Slides
**What goes wrong:** Embedded SVG fills entire slide, or is too small, with no visible control
**Why it happens:** SVG viewBox and Marp's image scaling interact unexpectedly
**How to avoid:** Use Marp's image sizing syntax: `![w:800px](img/architecture.svg)` or `![fit](img/architecture.svg)` to control dimensions
**Warning signs:** Diagram overflows slide boundaries or appears as a tiny thumbnail

### Pitfall 4: Gantt axisFormat with dateFormat X
**What goes wrong:** Gantt x-axis shows Unix timestamps (large numbers) instead of human-readable week labels
**Why it happens:** `axisFormat` default is `%Y-%m-%d` which formats Unix timestamps as raw dates from 1970
**How to avoid:** Set `axisFormat Week %W` or `axisFormat %j` (day-of-year) when using `dateFormat X`
**Warning signs:** x-axis labels show "1970-01-01" or millisecond values

### Pitfall 5: Marp theme directive placement
**What goes wrong:** `theme: gaia` applied mid-document has no effect; slides revert to default
**Why it happens:** `theme` is a global directive — must be in front matter (first `---` block), not as HTML comment
**How to avoid:** Always set theme in YAML front matter: `--- \n marp: true \n theme: gaia \n ---`
**Warning signs:** Slides render with default white theme despite `theme: gaia` directive

---

## Code Examples

### Marp Front Matter (Complete)
```markdown
---
marp: true
theme: gaia
paginate: true
size: 16:9
header: "AI Context — Customer Intelligence Platform"
footer: "Confidential — March 2026"
---
```

### Per-Slide Local Directives
```markdown
<!-- _class: lead invert -->
<!-- _paginate: false -->
<!-- _header: "" -->
<!-- _footer: "" -->
```

### Marp Image Sizing
```markdown
![w:900px h:450px](img/architecture.svg)
![fit](img/gantt.svg)
![bg right:40%](img/logo.png)
```

### mmdc Render Command
```bash
# Single diagram
mmdc -i proposal/diagrams/architecture.mmd -o proposal/img/architecture.svg -t default

# All diagrams (shell glob)
for f in proposal/diagrams/*.mmd; do
  name=$(basename "$f" .mmd)
  mmdc -i "$f" -o "proposal/img/${name}.svg"
done
```

### Marp Export Commands
```bash
# PDF (primary deliverable)
marp proposal/proposal.md --pdf --allow-local-files -o proposal/proposal.pdf

# HTML (interactive deck)
marp proposal/proposal.md --allow-local-files -o proposal/proposal.html
```

### GFM Table: Cost Comparison
```markdown
| Solution | Monthly Cost | AI API | Agents | Self-Hosted |
|----------|-------------|--------|--------|-------------|
| AI Context (this project) | ~$8–15/mo infra | Pay-per-use | Unlimited | Yes |
| Intercom Fin AI | $29–99/seat/mo | Bundled | Per seat | No |
| Zendesk AI | $50–115/seat/mo | Bundled | Per seat | No |
| Freshdesk Freddy AI | $29–79/seat/mo | Bundled | Per seat | No |
```

---

## Cost Estimation Data (For Proposal Slides)

### Infrastructure (Self-Hosted, v1)
| Component | Provider | Monthly Cost | Notes |
|-----------|----------|-------------|-------|
| VPS (4 vCPU, 8GB RAM) | Hetzner CX32 | ~€6.80 (~$7.50) | Runs all Docker services |
| Storage backup | Hetzner Volume | ~€2–5 | Optional |
| DNS / domain | Cloudflare | ~$0–2 | Free tier sufficient |
| **Total infra** | | **~$10–15/mo** | |

Source: Hetzner pricing confirmed via web search (March 2026)

### AI API (Estimated for moderate support team, ~1,000 conversations/month)
| API | Model | Estimated Monthly | Assumptions |
|-----|-------|------------------|-------------|
| Gemini (extraction) | Gemini 2.5 Flash | ~$2–8/mo | ~5K tokens/conversation extracted; $0.30/$1.00 per MTok |
| Anthropic (assist) | Claude 3.5/4 Sonnet | ~$15–45/mo | ~10K tokens/conversation assist; $3/$15 per MTok |
| **Total AI API** | | **~$17–53/mo** | Scales linearly with conversation volume |

Source: Anthropic $3 input / $15 output per MTok (March 2026); Gemini 2.5 Flash $0.30 input / $1.00 output per MTok

### Licensing
| Component | License | Cost |
|-----------|---------|------|
| Chatwoot | MIT (self-hosted community) | $0 |
| Langflow | MIT | $0 |
| Twenty CRM | AGPL-3.0 | $0 |
| FastAPI | MIT | $0 |
| PostgreSQL | PostgreSQL License | $0 |
| Redis | BSD | $0 |
| **Total licensing** | | **$0** |

### Development Time (Ballpark, v1)
| Phase | Estimate | Notes |
|-------|----------|-------|
| Phase 1: Infrastructure | 1–2 weeks | Docker Compose, networking, Nginx |
| Phase 2: Ingestion | 2–3 weeks | Webhook, Gemini extraction, voice |
| Phase 3: Agent Assist | 2–3 weeks | Claude pipeline, SSE streaming |
| Phase 4: Widget | 2–3 weeks | Dashboard App iframe, React widget |
| Phase 5: CRM Enrichment | 1–2 weeks | Twenty CRM write-back |
| Phase 6: Proposal | 0.5–1 week | This document |
| **Total** | **8.5–14 weeks** | 2–3.5 months for one engineer |

### SaaS Comparison (10-agent team)
| Product | Monthly Cost (10 agents) | AI Included | Data Sovereignty |
|---------|------------------------|-------------|-----------------|
| AI Context | ~$27–68/mo total | Pay-per-use | Full (self-hosted) |
| Intercom Fin AI | $290–990/mo | Bundled | No |
| Zendesk AI | $500–1,150/mo | Bundled | No |
| Freshdesk Freddy AI | $290–790/mo | Bundled | No |

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Mermaid rendered via CDN script in HTML | Pre-render to SVG with mmdc | ~2022 onward | Reliable PDF export without --html flag |
| Marp `<!-- class: -->` (no underscore) | `<!-- _class: -->` (underscore = local) | Marpit v2 | Missing underscore applies class globally (all slides) |
| npm install marp-cli | pnpm add -g @marp-team/marp-cli | N/A for this project | Project uses pnpm exclusively (CLAUDE.md) |
| Gantt with YYYY-MM-DD dates | dateFormat X with week offsets | Mermaid ≥8 | Calendar-independent roadmaps |

**Deprecated/outdated:**
- `--no-stdin`: Not a valid marp-cli flag in current versions; STATE.md references it only as a pattern confirmation signal, not a required flag
- `marp-core` direct usage: Use `marp-cli` instead; marp-core is the library, marp-cli is the tool

---

## Open Questions

1. **Marp theme: gaia vs. custom CSS**
   - What we know: `gaia` is a built-in Marp theme with professional dark variant (`invert` class); custom CSS requires separate `.css` file and `--theme` flag
   - What's unclear: Whether `gaia` colors match project brand preferences
   - Recommendation: Start with `gaia` theme; defer custom CSS to if stakeholder review requests it

2. **mmdc SVG output width for architecture diagrams**
   - What we know: mmdc defaults to width 800px; complex architecture diagrams may be too small on 16:9 slides
   - What's unclear: Exact node count in architecture diagram (determines needed width)
   - Recommendation: Use `mmdc -i ... -o ... -w 1200` for architecture diagram; test in PDF preview before finalizing

3. **PDF vs. HTML as primary review artifact**
   - What we know: PDF is universally viewable; HTML allows Marp presenter mode with speaker notes
   - What's unclear: How stakeholders will consume the deck (email attachment vs. browser link)
   - Recommendation: Deliver PDF as primary; include HTML for presenter use

---

## Validation Architecture

`workflow.nyquist_validation` is not set to `false` in `.planning/config.json` — validation section is included.

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (already configured in project) |
| Config file | `fastapi/pytest.ini` |
| Quick run command | `pytest fastapi/tests/ -x -q` |
| Full suite command | `pytest fastapi/tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PROP-01 | `marp proposal.md --pdf` exits 0 and produces `proposal.pdf` | smoke | `test -f proposal/proposal.pdf && echo OK` | ❌ Wave 0 |
| PROP-01 | `marp proposal.md` exits 0 and produces `proposal.html` | smoke | `test -f proposal/proposal.html && echo OK` | ❌ Wave 0 |
| PROP-04 | All `.mmd` files render to SVG without error | smoke | `for f in proposal/diagrams/*.mmd; do mmdc -i "$f" -o /tmp/test.svg || exit 1; done` | ❌ Wave 0 |
| PROP-05 | Gantt SVG contains expected section labels | manual | Visual inspection of `proposal/img/gantt.svg` | N/A |
| PROP-06 | Cost table present in proposal.md | content | `grep -q "Hetzner" proposal/proposal.md && grep -q "Anthropic" proposal/proposal.md` | ❌ Wave 0 |
| PROP-07 | All three audience sections present | content | `grep -c "For Business\|For Technical\|Roadmap" proposal/proposal.md` | ❌ Wave 0 |
| PROP-08 | Human review checkpoint documented | manual | Human reads proposal and approves before Phase 7 | N/A |

Note: PROP-02, PROP-03 are content quality requirements validated by human review (PROP-08), not automatable.

### Sampling Rate
- **Per task commit:** `test -f proposal/proposal.pdf` (confirm export artifact exists)
- **Per wave merge:** All smoke tests + mmdc render check
- **Phase gate:** Human visual review of both PDF and HTML exports before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `proposal/diagrams/` directory — create before authoring `.mmd` files
- [ ] `proposal/img/` directory — create before running mmdc
- [ ] Tool install: `pnpm add -g @marp-team/marp-cli` — marp not yet in PATH
- [ ] Verify `mmdc` functional: `mmdc --version` (already confirmed 11.12.0)

---

## Sources

### Primary (HIGH confidence)
- STATE.md Phase 06 decisions — locked authoring decisions (dateFormat X, SVG embed syntax, dual-export, Opportunity framing, Freshdesk as 4th SaaS comparison row, mmdc Puppeteer behavior)
- [marp.app](https://marp.app/) — built-in themes (default, gaia, uncover), CLI overview
- [marp-team/marp-cli GitHub](https://github.com/marp-team/marp-cli) — --pdf, --allow-local-files, --output flags
- [marpit.marp.app/directives](https://marpit.marp.app/directives) — global vs local directives, underscore prefix for local scope
- [mermaid-js/mermaid-cli GitHub](https://github.com/mermaid-js/mermaid-cli) — mmdc -i -o flags, SVG output
- [mermaid.ai/open-source/syntax/gantt.html](https://mermaid.ai/open-source/syntax/gantt.html) — dateFormat X, axisFormat, section/task syntax
- Local environment: `mmdc --version` → 11.12.0 (confirmed functional)
- Local environment: `which marp` → not found (must install in Wave 0)

### Secondary (MEDIUM confidence)
- [Anthropic pricing page](https://platform.claude.com/docs/en/about-claude/pricing) — $3/$15 per MTok for Claude 3.5/4 Sonnet (verified via web search)
- [Google AI Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) — Gemini 2.5 Flash $0.30/$1.00 per MTok (web search, multiple sources agree)
- [Hetzner CX32](https://www.hetzner.com/cloud) — €6.80/month for 4 vCPU 8GB (web search + Grok confirmation)
- DEV Community: Technical presentations with Marp and Mermaid — CDN approach pitfalls documented

### Tertiary (LOW confidence)
- SaaS competitor pricing (Intercom, Zendesk, Freshdesk) — web search; pricing changes frequently; use as ballpark only, note in proposal as approximate

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — mmdc version confirmed locally; marp-cli install command from official npm package; pnpm is project standard
- Architecture: HIGH — Marp directives from official marpit docs; SVG embed pattern from STATE.md confirmed decisions; Gantt syntax from mermaid official docs
- Pitfalls: HIGH — --allow-local-files requirement confirmed in marp-cli docs; mmdc Puppeteer behavior documented in STATE.md; other pitfalls from official Marp discussions
- Cost estimates: MEDIUM — pricing verified from official sources as of March 2026 but AI API prices change; marked as ballpark in proposal

**Research date:** 2026-03-13
**Valid until:** 2026-04-13 (AI API pricing changes frequently; infra pricing is stable for 90 days)
