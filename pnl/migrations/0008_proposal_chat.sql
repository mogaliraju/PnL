-- Proposal chat with the presales-proposal Agent Skill on the Claude API (design/PROPOSALS.md section 11).
-- New tables and one new nullable column only; nothing existing changes. The app never removes rows.

-- One row per proposal conversation. `messages` is the Claude API conversation (needed to continue it),
-- `display` is what the chat shows, `state` is the skill's latest proposal_state block.
CREATE TABLE IF NOT EXISTS proposal_chat (
  id serial PRIMARY KEY,
  project_id text NOT NULL,
  version_id text NOT NULL,
  version_no int NOT NULL,
  created_by text NOT NULL,
  title text NOT NULL DEFAULT '',
  status text NOT NULL DEFAULT 'idle' CHECK (status IN ('idle', 'running', 'failed')),
  stage text NOT NULL DEFAULT '',
  error text,
  container_id text,
  skill_id text,
  skill_version text,
  model_id text,
  system_prompt text NOT NULL DEFAULT '',
  commercials text,
  messages text NOT NULL DEFAULT '[]',
  display text NOT NULL DEFAULT '[]',
  state text,
  file_ids text NOT NULL DEFAULT '[]',
  user_turns int NOT NULL DEFAULT 0,
  input_tokens int NOT NULL DEFAULT 0,
  output_tokens int NOT NULL DEFAULT 0,
  cache_read_tokens int NOT NULL DEFAULT 0,
  cache_write_tokens int NOT NULL DEFAULT 0,
  cost_usd numeric(10, 4) NOT NULL DEFAULT 0,   -- token cost at list prices (proposal_chat.PRICES), excluding container time
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS proposal_chat_project_idx ON proposal_chat (project_id, created_at);
CREATE INDEX IF NOT EXISTS proposal_chat_user_idx ON proposal_chat (created_by, created_at);

-- Word files a chat produced are stored as ordinary proposal rows, linked back to the chat.
ALTER TABLE proposal ADD COLUMN IF NOT EXISTS chat_id int;

-- Sample proposals admins add to the skill (as text). Switched off, never removed.
CREATE TABLE IF NOT EXISTS proposal_skill_sample (
  id serial PRIMARY KEY,
  title text NOT NULL,
  module text NOT NULL DEFAULT 'any' CHECK (module IN ('dataeng', 'ai', 'hybrid', 'any')),
  filename text NOT NULL,
  body text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  created_by text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Every skill version the app published to the Claude API. Chats use the newest row.
-- `base_zip` holds an uploaded replacement skill; when it is null the repo copy was used.
CREATE TABLE IF NOT EXISTS proposal_skill_release (
  id serial PRIMARY KEY,
  skill_id text NOT NULL,
  version_id text NOT NULL,
  note text NOT NULL DEFAULT '',
  base text NOT NULL DEFAULT 'repo',
  base_zip bytea,
  sample_ids text NOT NULL DEFAULT '[]',
  file_count int NOT NULL DEFAULT 0,
  created_by text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
