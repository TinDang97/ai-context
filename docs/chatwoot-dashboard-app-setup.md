# Chatwoot Dashboard App Setup — Spike Validation Guide

This guide documents how to create a Chatwoot Dashboard App pointing to the spike page at `/spike/dashboard`. Follow these steps to validate the iframe embedding mechanism before Phase 4 widget development.

---

## Prerequisites

Before starting, ensure:

1. **Stack is running:** `make up` completes with all services healthy
2. **Chatwoot database is initialized:** `make chatwoot-prepare` has been run at least once
3. **Admin account created in Chatwoot:** Open `http://localhost` in a browser and complete the initial setup wizard (create super-admin account, create workspace/account)
4. **At least one conversation exists:** Create a test contact and conversation in Chatwoot so the Dashboard App has context to inject

---

## Step-by-Step: Create the Dashboard App

1. Open Chatwoot in your browser: `http://localhost`
2. Sign in as an admin user
3. Navigate to **Settings** (gear icon in sidebar)
4. Select **Integrations** from the left navigation
5. Click **Dashboard Apps**
6. Click **+ Add new Dashboard App**
7. Fill in the form:
   - **Name:** `AI Context Spike` (or any descriptive name)
   - **URL:** `http://localhost/spike/dashboard`
8. Click **Create**

---

## Verifying the Setup

1. Navigate to the **Conversations** section in Chatwoot
2. Open any existing conversation (or create a test one)
3. In the agent panel, look for a new tab or panel labeled with the Dashboard App name ("AI Context Spike")
4. The spike page should appear embedded in the sidebar iframe

---

## Acceptance Criteria Checklist

Verify all four criteria in the browser after opening a conversation:

- [ ] **postMessage received:** The spike page shows a JSON payload with conversation data. Status indicator changes from "Waiting for postMessage..." to "Connected". The `<pre id="output">` element displays non-empty JSON (not "No appContext received yet.")
- [ ] **Iframe resizes correctly:** No scrollbars or overflow visible in the sidebar panel. The spike page fills the available iframe space without horizontal or vertical overflow.
- [ ] **Context injection proven:** The output JSON displays at least one of: `conversation.id`, `contact.name`, or `currentAgent.name` populated from the actual open conversation.
- [ ] **Fetch context button works:** Clicking "Fetch Context" triggers a fresh `chatwoot-dashboard-app:fetch-info` postMessage. The "All received postMessage events" log at the bottom shows a new entry after clicking.

---

## What to Observe

- **Status indicator** (top of page): Changes from yellow "Waiting for postMessage..." to green "Connected" when first postMessage arrives
- **Output panel** (dark background): Displays formatted JSON with `conversation`, `contact`, and `currentAgent` keys extracted from the Chatwoot payload
- **Timestamp:** Shows ISO timestamp of last received message
- **Event log** (bottom): Appended list of all postMessage events received since page load, useful for debugging the raw payload format

---

## Troubleshooting

### Spike page doesn't appear in Chatwoot sidebar

- Confirm the Dashboard App URL is exactly `http://localhost/spike/dashboard` (no trailing slash)
- Verify Nginx is routing `/spike/` to FastAPI: `curl -I http://localhost/spike/dashboard` should return `200 OK`
- Check that FastAPI is running: `make logs fastapi` and look for any startup errors

### "Waiting for postMessage..." never changes

- Chatwoot only sends `appContext` postMessage when a conversation is open AND the Dashboard App is visible in the sidebar
- Switch to a different conversation and back to trigger a fresh postMessage
- Check the browser console (F12) for any JavaScript errors in the spike page iframe
- Chatwoot may not send `appContext` on first load — try clicking away from the conversation and back

### Spike page shows but no conversation data

- Confirm you have a real conversation open (not an empty/test one with no contacts)
- Some Chatwoot versions may send `appContext` with partial data — check the raw event log at the bottom of the spike page for the actual payload structure

### Stack is not running

- Run `make up` and wait for all services to reach healthy status
- Run `make chatwoot-prepare` if Chatwoot shows database errors
- Check `make logs` for any service startup failures

---

## Fallback Path

If any acceptance criterion fails and cannot be resolved by Chatwoot configuration:

**Known limitation:** Chatwoot Dashboard App iframe postMessage API behavior may differ between Chatwoot versions or deployment configurations. The specific payload structure and timing of `appContext` events is not publicly documented beyond community reports.

**Browser Extension Fallback (Phase 4):** If iframe embedding is not viable, Phase 4 will use a browser extension approach:
- Extension injects the widget UI directly into the Chatwoot DOM
- Extension reads conversation data from the Chatwoot page DOM (not postMessage)
- No dependency on Chatwoot Dashboard App API
- Works independently of Chatwoot version

Document any failures with:
1. The specific criterion that failed
2. The observed behavior (screenshots helpful)
3. Browser console errors (if any)
4. Chatwoot version (`docker inspect ai-context-chatwoot-1 | grep Image`)

This documentation becomes the input for the Phase 4 widget architecture decision.

---

*Phase: 01-infrastructure*
*Plan: 03 — Dashboard App Spike*
*Validated: [DATE — fill in after verification]*
