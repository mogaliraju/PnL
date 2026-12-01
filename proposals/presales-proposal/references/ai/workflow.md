# AI Proposal Module

Use for GenAI, agentic AI, analytical AI agents, document intelligence, predictive ML, AI POCs and AI readiness proposals. This module is newer than the Data Engineering one, so it leans on discovery: when the user has little detail, propose a sensible shape and let them correct it rather than asking for everything.

## Engagement types (element C3)

| Type | Typical ask | Notes |
|---|---|---|
| **AI readiness & use-case discovery** | "Help us figure out where AI fits" | Workshops, use-case backlog, prioritization, data readiness check, roadmap. Short, fixed fee. |
| **Knowledge assistant (RAG)** | "Chatbot over our policies / manuals / SharePoint" | Retrieval over documents, citations, access-aware answers. |
| **Analytical AI agent (talk to data)** | "Ask questions of our sales data in plain English" | Agent over a governed semantic model or lakehouse. The data model comes first, then the agent. Often a hybrid with the Data Engineering module. |
| **Agentic process automation** | "Agent that reads emails and creates tickets / updates SAP" | Multi-step agents that call tools and systems, with human approval on actions. |
| **Document intelligence** | "Extract fields from invoices / contracts / forms" | OCR plus LLM extraction, validation rules, straight-through processing rate. |
| **Predictive ML** | "Forecast demand / predict churn / detect anomalies" | Classic ML lifecycle, feature engineering, MLOps. |

Delivery shape is asked separately (A2) because any of these can be a POC, a pilot or a production build.

If the user cannot name the type, ask what the AI should do for whom, then map it yourself and confirm in the playback.

## Module essentials

### All AI engagements
| # | Element | Blocking? | Default |
|---|---|---|---|
| A1 | The use case(s): what the AI does, for whom and what task or decision it improves (1 to 3 use cases) | Blocking | none |
| A2 | Delivery shape: POC, pilot/MVP, production, or POC then production | Blocking | none |
| A3 | Users and channel: who, roughly how many, where they use it (Teams, web app, mobile, inside an existing app) | Defaultable | Internal users, web app plus Microsoft Teams |
| A4 | Data and knowledge sources: systems, document stores, databases, semantic models, APIs, with rough volume | Blocking | none |
| A5 | Data sensitivity and compliance: PII, health or financial data, regulations, residency | Defaultable | Internal confidential data, no special category data, hosted in the client's region |
| A6 | Platform and model preference: Azure AI Foundry (Azure OpenAI), Microsoft Fabric data agents, Copilot Studio, AWS Bedrock, Databricks Mosaic AI, Google Vertex AI; any model mandates or restrictions | Defaultable | The client's existing cloud; Azure AI Foundry if they are on Microsoft |
| A7 | Read-only answers or actions in other systems (CRM, ITSM, ERP)? | Defaultable | Read-only answers |
| A8 | Success metrics: accuracy target, time saved, deflection rate, adoption | Defaultable | Agreed in discovery against a golden evaluation set |
| A9 | Human in the loop, audit and responsible AI requirements | Defaultable | Human approval for any action; content safety filters on; full conversation audit log |
| A10 | Languages | Defaultable | English |
| A11 | Run-cost expectations (monthly budget for model consumption, hosting) | Defaultable | Indicative monthly run-cost estimate provided; consumption borne by client |

### Type-specific
| # | Applies to | Element | Blocking? | Default |
|---|---|---|---|---|
| A12 | Analytical agent | Is the data already modelled (lakehouse, warehouse, Power BI semantic model)? Which subject areas? | Blocking | none |
| A13 | Knowledge assistant | Document types, count or size, update frequency, whether answers must respect existing document permissions | Blocking (approximate) | none |
| A14 | Agentic automation | The process steps today, systems touched, volume per day, which steps need approval | Blocking | none |
| A15 | Document intelligence | Document types, monthly volume, fields to extract, target straight-through rate | Blocking | none |
| A16 | Predictive ML | Target to predict, history available (months or years), prediction cadence, where predictions are consumed | Blocking | none |
| A17 | Readiness | Number of business units or functions to cover, stakeholders available for workshops | Defaultable | 3 to 4 functions, 6 to 8 workshops |

Module default timeline (C6): readiness 3 to 4 weeks; POC 4 to 6 weeks; pilot or MVP 8 to 12 weeks; production 12 to 20 weeks; POC then production quoted as two phases with the production phase indicative.

## Suggested rounds
- **Round 2 (use case and data):** A1 (if not yet clear), A2, A4 and the one type-specific blocking item.
- **Round 3 (constraints):** A3, A5, A6, A7 as defaults to confirm.
- **Final round:** A8 to A11 plus the common commercials items, mostly as defaults.

When the user says they have very little information (common for early AI conversations), recommend the **readiness** or **POC** shape and say so in the playback. A tightly scoped POC with clear exit criteria is easier to sell and to deliver than a vague production quote.

## Hybrid with Data Engineering
If the AI use case depends on data that is not yet integrated or modelled (very common for analytical agents), propose a hybrid: Phase 1 builds the governed data foundation using the Data Engineering module, Phase 2 adds the AI agent. Ask the Data Engineering blocking items (D1, D4, D7) as well.

## Drafting
- Section order and guidance: `proposal_structure.md`.
- Reusable text (solution approach, principles, architecture layer descriptions, responsible AI, evaluation, standard out-of-scope and assumptions, risk rows, POC exit criteria, run-cost lines): `content_library.md`.
- Company boilerplate: `../shared/boilerplate.md`. Use only the company sections (front matter, confidentiality, value proposition or Cloud4C intro). Skip the medallion text unless the proposal is a hybrid.
- Component diagram: see the AI examples in `../shared/diagrams.md`. Do not reuse `assets/reference_architecture.png` or `assets/logical_architecture.png` for a pure AI proposal; they show a data lake.

## Research checklist (when a search tool is available)
- Model availability in the client's region on the chosen platform (Azure AI Foundry, Bedrock, Vertex).
- Current per-token pricing for the shortlisted models, for the run-cost estimate.
- Current product names (Microsoft rebrands AI services often, e.g. Azure AI Studio to Azure AI Foundry).
- Any relevant regulation the client named (EU AI Act obligations, sector rules).
Without search, keep model names generic ("a GPT-class model on Azure AI Foundry", "Claude on Amazon Bedrock") and mark pricing indicative.
