---
name: presales-proposal
description: "Parent proposal agent for AutomatonsX and Cloud4C presales. Runs a guided chat interview that collects the essential elements of a proposal, then generates a branded Word (.docx) proposal. Routes to two modules: Data Engineering and Analytics (Microsoft Fabric, Azure, Databricks, data lakes, lakehouses, warehouses, ETL/ELT, migrations such as Synapse to Fabric, Power BI, Purview governance) and AI (GenAI assistants, RAG and knowledge bots, agentic AI and automation, analytical AI agents over data, ML and predictive models, AI POCs, AI readiness assessments). Use this skill WHENEVER someone wants to create, draft, scope or build a proposal, techno-commercial proposal, SOW response or scope-of-work document, or types /dataeng-proposal, /ai-proposal or /proposal, even if they only say 'make a proposal for a client', 'I need an AI proposal' or upload a BRD/SOW/RFP to turn into one."
---

# Presales Proposal Agent (parent skill)

This skill turns a chat conversation into a client-ready proposal. It works in two stages that must not be merged:

1. **Interview**: collect the essential elements through a short, friendly question-and-answer flow.
2. **Generate**: only after the essentials are confirmed, draft the content and build the `.docx`.

A proposal built on guessed inputs gets rejected in review, which wastes more of the salesperson's time than three rounds of questions would. That is why the interview comes first. It is also why the interview must stay light: people abandon a chat that feels like a form.

All paths below are relative to this skill's directory. In a hosted container the skill usually lives at `/skills/presales-proposal/`. On claude.ai it may be under `/mnt/skills/...`. Find it once with `ls -d /skills/presales-proposal /mnt/skills/*/presales-proposal 2>/dev/null` and reuse that path.

---

## 1. Route the request

Pick the module from the user's words, slash command or uploaded documents:

| Signal | Module | Read next |
|---|---|---|
| `/dataeng-proposal`, data platform, lakehouse, Fabric, Synapse, Databricks, ETL, migration, Power BI, Purview, data governance | **Data Engineering** | `references/dataeng/workflow.md` |
| `/ai-proposal`, GenAI, LLM, chatbot, copilot, RAG, knowledge assistant, agents, agentic, automation with AI, ML model, prediction, forecasting, AI POC, AI readiness | **AI** | `references/ai/workflow.md` |
| `/proposal` or nothing specific | Ask (see below) | |
| Both (e.g. "Fabric lakehouse plus an AI agent on top") | **Hybrid**: run Data Engineering as the base and add the AI scope block | both workflow files |

If the route is unclear, ask one question with options, for example: "Is this a Data Engineering proposal, an AI proposal or a mix of both?" Do not guess between them, because the two modules ask different questions and produce different scope sections.

Always read `references/conversation.md` before the first interview question. It defines how questions are asked, batched, tracked and played back in chat.

---

## 2. Run the interview

Follow `references/conversation.md`. In short:

- Every proposal needs the **common essentials** listed in `references/conversation.md` (client, brand, engagement type, problem statement plus commercials posture). The module workflow file adds its own **module essentials**.
- Ask in small rounds (3 to 5 questions), each question with suggested options or a sensible default so the user can answer quickly ("1b, 2 default, 3: 12 weeks").
- Read any uploaded BRD, SOW, RFP or notes first and ask only for what is genuinely missing.
- Split every element into **blocking** (cannot write a credible proposal without it) and **defaultable** (a reasonable default exists and will be listed under Assumptions).
- Never ask for something the user already said earlier in the chat.
- When blocking elements are complete, play back a short summary plus the defaults you will assume, then wait for a clear go-ahead.

If the user says "just generate it" before the blocking items are complete, generate anyway, but mark every unknown in the document as **[TBC: what is needed]** and list those items at the end of your chat reply. Respecting the user's call beats holding the proposal hostage.

---

## 3. Generate

Once the user confirms the playback:

1. **Content**: follow the module's `proposal_structure.md` for section order and writing guidance.
2. **Brand boilerplate**: take company text only from the matching brand set in `references/shared/boilerplate.md` (Cloud4C set or AutomatonsX set). Never mix the two brands in one document.
3. **Diagram**: generate the per-project component architecture diagram with `scripts/gen_component_diagram.py` (see `references/shared/diagrams.md`; AI layouts are covered there too).
4. **Build**: write the JSON spec and run `scripts/build_proposal.js` (schema in `references/shared/builder.md`).
5. **Validate and deliver**: see section 4.

### House writing rules for every proposal
- Tailored, never templated: the client's name, systems and goals appear throughout. No leftover "CUSTOMER" or another client's name.
- First person plural ("AutomatonsX will", "We propose").
- Bold lead-ins on scope bullets.
- Commercials and sizing are always labelled *indicative, subject to confirmation*.
- Every proposal has explicit **Out of Scope** and **Assumptions** sections. Defaults accepted during the interview go into Assumptions.
- Punctuation: do not use em dashes or en dashes anywhere in the proposal text (use commas, colons, parentheses or a plain hyphen). Do not place a comma directly before or after the word "and".

---

## 4. Build, validate and deliver

```bash
SK=<skill-dir>
OUT=/mnt/user-data/outputs      # use this if it exists, otherwise ./outputs
mkdir -p "$OUT/_assets"
python3 $SK/scripts/gen_component_diagram.py diagram_spec.json "$OUT/_assets/component_arch.png"
node $SK/scripts/build_proposal.js spec.json "$OUT/<Client>_<Type>_Proposal_<vN>.docx"
python3 $SK/scripts/clean_docx.py "$OUT/<Client>_<Type>_Proposal_<vN>.docx"
```

`clean_docx.py` removes empty folder entries from the .docx ZIP. Without it, SharePoint and OneDrive can fail to open or co-edit the file.

- The container may have **no network access**. Do not run `npm install` or `pip install` there. The builder already looks for a preinstalled global `docx` package. If it exits with code 3, tell the user the document engine is unavailable in this environment and offer the content as Markdown instead.
- If a docx validator is available (for example `/mnt/skills/public/docx/scripts/office/validate.py` or `/skills/docx/scripts/office/validate.py`), run it. If none exists, open the file with `python3 -c "import zipfile;zipfile.ZipFile('<file>').testzip()"` as a minimum check.
- Look at the rendered diagram PNG before embedding it.
- Deliver the file the way the host supports: `present_files` on claude.ai. In an API host, saving the file in the outputs folder is enough, because the application downloads it by its file id.
- In chat, reply with a short summary: what was generated, key assumptions taken, any [TBC] items. Do not paste the proposal back into chat.

### Revisions
When the user asks for changes after generation, edit the spec and rebuild with an incremented version (V0.1 to V0.2). Keep the previous file. Only re-interview if the change alters the engagement type or brand.

---

## 5. Research and current facts

Pricing, SKUs, model names and service names go stale quickly. If a web search tool is available, verify them before drafting (Fabric capacity SKUs, Azure OpenAI or Foundry model availability per region, Bedrock model availability, Purview licensing). If no search tool is available, keep the figures generic, label them indicative and add "Pricing to be validated at the time of submission" to Assumptions. Never present remembered prices as confirmed.

---

## Reference map
- `references/conversation.md`: chat interview protocol, common essentials, playback format, optional state block for host apps.
- `references/dataeng/workflow.md`: Data Engineering engagement types and essentials. Also `proposal_structure.md`, `migration.md`, `purview.md` in the same folder.
- `references/ai/workflow.md`: AI engagement types and essentials. Also `proposal_structure.md` and `content_library.md` in the same folder.
- `references/shared/boilerplate.md`: Cloud4C and AutomatonsX company text.
- `references/shared/builder.md`: JSON spec for the document builder.
- `references/shared/diagrams.md`: component diagram spec (data and AI variants).
- `assets/`: brand logos and the standard data architecture images.
