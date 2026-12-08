-- Commercials assistant (design/COMMERCIALS_ASSISTANT.md): reads an uploaded proposal and drafts the
-- resource plan per phase plus other costs. New table only; nothing existing changes. The app never removes rows.
-- The draft is applied in the browser as unsaved changes, so this table is the only thing the assistant writes.

CREATE TABLE IF NOT EXISTS commercials_chat (
  id serial PRIMARY KEY,
  project_id text,                       -- null while the project is not saved yet
  created_by text NOT NULL,
  title text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'idle' CHECK (status IN ('idle', 'running', 'failed')),
  stage text NOT NULL DEFAULT '',
  error text,
  model_id text,
  system_prompt text NOT NULL DEFAULT '',
  context text NOT NULL DEFAULT '{}',    -- catalog, rate card, project facts and hours basis the chat started with
  source_name text,                      -- the uploaded proposal
  source_file_id text,                   -- Claude API Files id (PDF), when the PDF went to the model as a document
  messages text NOT NULL DEFAULT '[]',   -- the Claude API conversation, append-only
  display text NOT NULL DEFAULT '[]',    -- what the drawer shows
  pending text,                          -- open ask_questions call waiting for the person's answers
  draft text,                            -- the latest validated draft (phases, resources, other costs)
  user_turns int NOT NULL DEFAULT 0,
  input_tokens int NOT NULL DEFAULT 0,
  output_tokens int NOT NULL DEFAULT 0,
  cache_read_tokens int NOT NULL DEFAULT 0,
  cache_write_tokens int NOT NULL DEFAULT 0,
  cost_usd numeric(10, 4) NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS commercials_chat_project_idx ON commercials_chat (project_id, created_at);
CREATE INDEX IF NOT EXISTS commercials_chat_user_idx ON commercials_chat (created_by, created_at);
