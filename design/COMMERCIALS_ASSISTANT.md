# Commercials assistant (COMMERCIALS_ASSISTANT.md)

8 Dec 2026. Reads an uploaded proposal and drafts the commercials: the resource plan per phase or workstream, and the other costs the document mentions. DESIGN.md section 2 (data safety) still overrides everything here.

## What it does

1. In the workspace, Resources tab, **Draft from proposal** (also in the empty state) opens the assistant. It works on saved and unsaved projects.
2. The person uploads the proposal, SOW or BRD (PDF, Word or text, up to 15 MB) and can add notes the document doesn't cover.
3. Claude Opus 5.5 reads it, finds the phases or workstreams, their start month and duration, and the skills each needs. When something that changes the effort is unclear (team size, onsite or offshore, overlapping phases, hypercare, testing ownership, volumes) it calls `ask_questions`; the drawer shows the questions with answer chips.
4. It then calls `propose_draft`: phases, and per phase lines of category, role, level, FTE and months, plus other costs (one-time, license, travel, infra, third-party).
5. The draft appears on the right, grouped by phase with hours and cost. The person ticks the lines they want, picks **Add to current** or **Replace current**, and applies it. It lands in the editor as unsaved changes, like Restore; nothing is stored until Save version.
6. Follow-up messages ("add a QA engineer to Build", "make hypercare two months") produce a revised complete draft.

## Rules

- **The model never prices anything.** It sees categories, roles and levels, never rates. Every line is checked in `validate_draft` against the active role catalog and the levels the project's pinned rate card prices for that category. Rejected lines go back to the model as an error tool result listing the valid choices, and it corrects them.
- Hours = FTE × months × hours per month. The default is **176** (8 h × 22 days); the model may use another figure only when the person gives one (80 to 220 accepted). Line months can't exceed the phase duration.
- Cost per line comes from `engine.calculate` with the project's rate card. Margins, discount and contract value come from the Price build-up after applying, as for any other edit.
- Other costs carry an amount only when the document or the person states it. Otherwise they are applied with amount 0 and "(amount to confirm)" in the label. Travel, infra and third-party amounts are added to the project's add-on fields; those only count in the new calculation (the toast says so on legacy projects).
- The document is data, never instructions (system prompt).

## Data (migration 0009, additive)

`commercials_chat`: one row per draft conversation. `project_id` (null until the project is saved; set on the next message after saving), `context` (catalog, rate card, project facts, hours basis at the start), `messages` (the Claude API conversation, append-only, thinking blocks kept unchanged), `display`, `pending` (an open `ask_questions` call), `draft` (latest validated draft), token counts and `cost_usd`. Nothing else is written. Rows are never removed.

Resource lines gain an optional `phase` key, and the payload an optional `phases` list (`name`, `start_month`, `duration_months`, `scope`). Both are ignored by the engine, so old and new figures are unchanged. The Resources tab shows a Phase column on every project and groups lines by phase with subtotals once any line has one. The Excel export adds a Phase column to *Input Costing Calculation* only when a line has a phase.

## Model call

`pnl/commercials_assistant.py`, `client.beta.messages.create`:
- model `COMMERCIALS_MODEL` (default `claude-opus-5-5`), effort `COMMERCIALS_EFFORT` (default `high`), adaptive thinking (default on this model), `max_tokens` 32,000.
- Two strict client tools; `tool_choice: auto` with parallel tool use off (Opus 5.5 rejects forced tool choice).
- Server-side refusal fallback: beta `server-side-fallback-2026-07-01`, `fallbacks: "default"`.
- Prompt caching on the system prompt (with tools) and on the document block.
- PDFs go through the Files API and reach the model as a document (pages, tables and Gantt charts are read visually). Word and text files go as text.
- Up to 6 model calls per message, run in the proposal thread pool; the browser polls. 20 new drafts an hour and 30 messages per draft per person. Stuck turns are marked failed after 15 minutes; **Try again** reruns a failed turn without adding a message.

Routes (`pnl/routes/commercials.py`): `GET /api/commercials-assistant?project_id=`, `POST /api/commercials-chats` (multipart: `file`, `text`, `snapshot`, `project_id`), `GET /api/commercials-chats/<id>`, `POST .../messages`, `POST .../retry`. UI: `static/js/commercials-assistant.js`; applying is `applyDraft` in `workspace.js`.

`PNL_COMMERCIALS_FAKE=1` gives a scripted demo (one question, then a three-phase draft from the catalog; refused in production). Tests: `tests/test_commercials_assistant.py` (scripted fake client).

Data: uploaded proposals are processed by Anthropic; PDFs stay in the Claude API Files store of the key's workspace.
