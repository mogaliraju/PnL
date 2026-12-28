# Go-live runbook: redesign 2026

Everything below is on branch `redesign-2026`. Production (Render + Neon) still runs `master` (tag `pre-redesign-2026`) and its database has none of the new tables yet. Follow these steps in order. Each step can be undone as described in BACKUP_AND_ROLLBACK.md.

## 0. Try it locally first (optional, recommended)

A copy of production with every migration applied (`pnl_try`) runs with:

```bash
DATABASE_URL=postgresql://localhost/pnl_try DATA_DIR=/tmp/pnl-try SECRET_KEY=local PNL_ASSISTANT_FAKE=1 \
  .venv/bin/python -m flask --app app run --port 5050
```

Sign in at http://127.0.0.1:5050 with your normal production username and password. `PNL_ASSISTANT_FAKE=1` gives a demo assistant that shows raw tool results without calling a model.

## 1. Fresh backup (5 minutes)

1. In the Neon console, create a branch named `pre-redesign-golive` (a server-side snapshot).
2. On this machine: `scripts/backup_production.sh` (dump, JSON copy, baseline figures, verified restore).

## 2. Prepare the assistant's models (can be done later; the app works without it)

The assistant calls **Claude Opus 5.5 on the Claude API** first, with a Claude Console API key (`ANTHROPIC_API_KEY`). If that call fails or declines before it has answered, the same question goes to the Bedrock models below. Either one alone is enough: without a Console key the assistant uses Bedrock only, and without Bedrock it uses the Claude API only. Prompts and tool results sent to the Claude API are processed by Anthropic outside India. If data must stay in India, set `ANTHROPIC_MODEL_ID=none` and use the GPT OSS setting below.

0. In the Claude Console (platform.claude.com), create an API key for the app, and set a spend limit on its workspace.
1. In the AWS console, Amazon Bedrock, region **Asia Pacific (Mumbai) `ap-south-1`**: enable model access for **Claude Opus 4.6** (main), **Claude Sonnet 4.5** and **gpt-oss-120b** (fallbacks, in that order). Anthropic asks for a short use-case form the first time.
   Claude is reached from Mumbai through the global cross-Region profile, so prompts and tool results may be processed in another AWS Region. GPT OSS runs in Mumbai. Set `BEDROCK_MODEL_ID=openai.gpt-oss-120b-1:0` and `BEDROCK_FALLBACK_MODEL_ID=none` if data must stay in India.
2. Create a Bedrock API key (long-term, or a short-term key for a trial).
3. Optional but recommended: create a SELECT-only Postgres role in Neon for the assistant's tools, and grant it `INSERT` on the assistant tables only:

   ```sql
   CREATE ROLE pnl_assistant LOGIN PASSWORD '<choose one>';
   GRANT SELECT ON ALL TABLES IN SCHEMA public TO pnl_assistant;
   ```

   (Run this yourself in the Neon SQL editor. The app's own migrations never create roles.)

## 3. Migrate the production database (2 minutes, additive only)

The runner refuses non-local databases unless you confirm the name. It applies migrations 0001–0005 in one transaction and rolls everything back if any existing row would change.

```bash
read -s DATABASE_URL && export DATABASE_URL        # paste the Neon URL
.venv/bin/python scripts/migrate.py --database-url "$DATABASE_URL" --production --dry-run
PNL_MIGRATE_CONFIRM=neondb .venv/bin/python scripts/migrate.py --database-url "$DATABASE_URL" --production
unset DATABASE_URL
```

The old app keeps working after this step: it ignores the new tables and columns.

## 4. Configure Render

In the Render dashboard for `pnl-automatonsx`, Environment:

| Variable | Value |
|---|---|
| `PNL_ENV` | `production` |
| `ANTHROPIC_API_KEY` | the Claude Console API key (step 2.0) |
| `ANTHROPIC_MODEL_ID` | `claude-opus-5-5` (`none` skips the Claude API and uses Bedrock only) |
| `ANTHROPIC_EFFORT` | optional, default `medium` (`low`, `medium`, `high`, `xhigh`, `max`) |
| `AWS_BEARER_TOKEN_BEDROCK` | the Bedrock API key (step 2), the fallback |
| `AWS_REGION` | `ap-south-1` |
| `BEDROCK_MODEL_ID` | `global.anthropic.claude-opus-4-6-v1` |
| `BEDROCK_FALLBACK_MODEL_ID` | `global.anthropic.claude-sonnet-4-5-20250929-v1:0,openai.gpt-oss-120b-1:0` (tried in order when a model fails before answering; `none` turns fallback off) |
| `ASSISTANT_DATABASE_URL` | the SELECT-only role's URL (step 2.3), optional |
| `PNL_BOOTSTRAP_ADMIN_PASSWORD` | leave empty unless the users table is empty |

Start command (also in `render.yaml`): `gunicorn --worker-class gthread --threads 8 --timeout 120 app:app`.

## 4b. Proposal chat (presales-proposal skill)

1. Apply migration 0008 to production with the step 3 commands (it adds the chat, sample and skill release tables and one nullable column).
2. Make sure `ANTHROPIC_API_KEY` is set (step 2.0).
3. After the deploy, sign in as an admin, open any saved project > Proposals > **Proposal skill**, add sample proposals if you have them and press **Publish**. New proposal chats use the published version.

## 4c. Commercials assistant (design/COMMERCIALS_ASSISTANT.md)

1. Apply migration 0009 with the step 3 commands. It only creates the `commercials_chat` table and two indexes; no existing table or row changes. Code deployed before the migration shows "needs database migration 0009" in the assistant and everything else works as before.
2. Needs `ANTHROPIC_API_KEY` (step 2.0). Optional: `COMMERCIALS_MODEL` (default `claude-opus-5-5`), `COMMERCIALS_EFFORT` (default `high`).
3. After the deploy: open a saved project, Resources > **Draft from proposal**, upload a short proposal, answer the questions, check the draft, apply it and **close without saving** (or Save version on a test project only).

## 4d. Level L0

1. Apply migration 0010 with the step 3 commands. It adds level L0 (ordered before L1) and an L0 rate of 7 USD/h on the published card and the open draft, for every category that already has a rate on that card. No existing row changes and saved projects keep their stored rate card. The runner now accepts migrations that only add rows: it checks that every original row is still there with the same values.
2. After the deploy: Rates and roles shows an L0 column at 7, and L0 appears in the level picker for those categories.

## 5. Deploy

Merge `redesign-2026` into `master` (a pull request is recommended) and let Render deploy. Then:

1. Sign in, open Projects, Dashboard, Rates and roles, Users and one project.
2. Run `verify_data.py` against a fresh dump of production (step 1 tooling) to confirm nothing changed.
3. Ask the assistant "Which open projects are below the AX target?".

## Rolling back

* Code: redeploy the previous Render deploy, or deploy tag `pre-redesign-2026`. No data change is needed: the old code ignores everything the migrations added.
* Data: restore the Neon branch or the dump into a new database and point `DATABASE_URL` at it (BACKUP_AND_ROLLBACK.md section 4).
