# presales-proposal: integration notes for the Presales app

This file is for developers. Claude does not need it at runtime.

## What the skill does
A chat agent that interviews the user (common essentials plus module essentials), plays back a summary, waits for "go", then builds a branded .docx proposal. Modules: Data Engineering (`/dataeng-proposal`) and AI (`/ai-proposal`). `/proposal` asks which one.

## Upload once
```bash
zip -r presales-proposal.zip presales-proposal/
```
Upload through the Claude Console (Skills) or the Skills API (`client.skills.create(...)`), in the workspace your app's API key belongs to. Store the returned `skill_id` plus (for production) the version id so later uploads do not silently change behaviour.

Constraints that shaped this skill:
- Skills run inside the code execution container: no network, no `pip`/`npm install`. The scripts only use preinstalled tools and fall back across several renderers.
- Skill files appear at `/skills/presales-proposal/` in the container.
- Generated files come back as `file_id`s in the code execution result blocks; download them with the Files API.

## One chat session = one container
```python
import anthropic
client = anthropic.Anthropic()

SYSTEM = """You are the AutomatonsX presales proposal assistant inside the Presales app.
Use the presales-proposal skill for every proposal request.
Emit the proposal_state block described in the skill's conversation protocol at the end of every reply."""

def chat_turn(session):
    resp = client.messages.create(
        model="claude-opus-5-5",            # or claude-sonnet-5-5 for lower cost
        max_tokens=16000,
        system=SYSTEM,
        container={
            **({"id": session["container_id"]} if session.get("container_id") else {}),
            "skills": [{"type": "custom", "skill_id": SKILL_ID, "version": SKILL_VERSION}],
        },
        tools=[{"type": "code_execution_20250825", "name": "code_execution"}],
        messages=session["messages"],
    )
    session["container_id"] = resp.container.id   # reuse so files survive between turns
    # Handle long builds: resend while stop_reason == "pause_turn" (same container id)
    return resp
```

Things to handle in the app:
- **pause_turn**: proposal builds can pause; append the assistant content and call again with the same container id.
- **Container expiry**: `resp.container.expires_at`. If a user returns after it expires, the interview text is still in `messages`, so the agent can rebuild; only generated files are lost.
- **proposal_state**: parse the JSON between `<proposal_state>` tags to drive a progress bar or a Generate button, then strip it before showing the reply.
- **Uploads (BRD, SOW, RFP)**: upload with the Files API and pass a `container_upload` content block in the user message.
- **Downloads**: collect `file_id`s from `bash_code_execution_tool_result` blocks and fetch with `client.files.download(...)`. Store the .docx against the opportunity in your tracker.
- **Web research (optional)**: add the server-side web search tool to `tools` so the agent can verify current SKUs and model pricing. Without it the agent labels prices indicative.

## Bedrock note
Agent Skills are documented for the Claude API, Claude Platform on AWS and Microsoft Foundry. Check current Amazon Bedrock documentation before planning to run this skill through the Bedrock runtime API; if it is not supported there, use the Claude API key from the Console org for this feature.

## Updating the skill
Upload the full folder as a new version (versions are full snapshots). Keep the `name` in SKILL.md unchanged.
