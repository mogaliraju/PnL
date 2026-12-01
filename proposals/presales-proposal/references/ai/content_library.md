# AI Content Library

Reusable, brand-neutral text blocks for AI proposals. Replace `<Brand>` with AutomatonsX or Cloud4C and `<Client>` with the client name. Always tailor; never paste a block untouched if a detail from the interview can make it specific.

## Contents
1. Solution approach paragraph
2. AI guiding principles (table)
3. Architecture layer descriptions by type
4. Security, privacy and responsible AI
5. Evaluation approach
6. POC exit criteria (table)
7. Standard out of scope
8. Standard assumptions
9. Risk and mitigation rows
10. Run-cost line items

---

## 1. Solution approach paragraph

<Brand> follows a use-case-first, evidence-driven approach to AI. We start by defining the decisions and tasks the solution must improve, agree how success will be measured, then build the smallest solution that proves value on <Client>'s own data. Every answer the solution gives is grounded in approved sources, governed by <Client>'s existing identity and access controls and measured against an agreed evaluation set before it reaches users. The architecture is model-agnostic, so models can be swapped as better or cheaper options emerge without rebuilding the solution.

For analytical agents add: The quality of an analytical agent depends on the quality of the data model beneath it. <Brand> therefore anchors the agent on a governed semantic model with clear business definitions, so the agent reasons over trusted measures rather than raw tables.

## 2. AI guiding principles

| Principle | Description |
|---|---|
| Grounded | Answers are based on <Client>'s approved data and documents, with citations or traceable queries. |
| Secure by design | Existing identity, permissions and data boundaries are respected; data stays in the agreed region. |
| Measurable | Quality is tracked against an agreed evaluation set, before go-live and continuously after. |
| Human in the loop | People approve consequential actions; the solution assists rather than decides alone. |
| Cost-aware | Model choice, caching and retrieval design are tuned for predictable run costs. |
| Model-agnostic | Components are decoupled so models and providers can be changed with minimal rework. |
| Operable | Logging, monitoring and versioning of prompts, models and data are built in from day one. |

## 3. Architecture layer descriptions

### Knowledge assistant (RAG)
- **Channel**: users ask questions in Teams or a web app; identity is passed through for permission checks.
- **Ingestion & indexing**: documents are extracted, cleaned, split into passages and indexed (keyword plus vector) on a schedule aligned to how often content changes.
- **Retrieval**: the most relevant passages the user is allowed to see are retrieved for each question.
- **Generation**: the model composes an answer only from retrieved passages and cites its sources; it says so when the answer is not in the content.
- **Guardrails**: content safety filters, prompt-injection defences and topic boundaries.
- **Operations**: conversation logging, feedback capture, quality and cost dashboards.

### Analytical AI agent
- **Semantic layer**: a governed model (e.g. Power BI semantic model or lakehouse views) with business-friendly names, definitions and relationships.
- **Agent**: interprets the question, plans the query, runs it against the semantic layer, then explains the result.
- **Transparency**: the generated query and the measures used are shown or logged so results can be verified.
- **Security**: row-level security and object permissions of the underlying model apply to the agent's answers.

### Agentic process automation
- **Trigger**: an event such as an incoming email, form or ticket starts the workflow.
- **Planner**: the agent breaks the task into steps and selects tools.
- **Tools**: controlled connectors to systems (CRM, ITSM, ERP) with least-privilege service identities.
- **Approval gate**: consequential actions wait for human approval; approvals are logged.
- **State & audit**: every step, input, output and decision is recorded for traceability.

### Document intelligence
- **Capture**: documents arrive from mailboxes, folders or upload portals.
- **Extraction**: OCR and layout analysis, then LLM-based field extraction into a defined schema.
- **Validation**: business rules and confidence thresholds; low-confidence items route to a reviewer.
- **Integration**: validated data is posted to the target system or data platform.

### Predictive ML
- **Data preparation**: historical data assembled and cleaned; features engineered and stored for reuse.
- **Training & validation**: candidate models compared on holdout data; explainability reported.
- **Deployment**: batch or real-time scoring; predictions written where users consume them (e.g. Power BI).
- **MLOps**: drift monitoring, scheduled retraining, model registry and versioning.

## 4. Security, privacy and responsible AI

- **Identity & access**: integration with <Client>'s identity provider (e.g. Microsoft Entra ID); users only see what they are already permitted to see.
- **Data protection**: data encrypted in transit and at rest, hosted in the agreed region; enterprise model endpoints that do not use <Client>'s data for model training.
- **Secrets & network**: credentials held in a key vault; private networking where required.
- **Content safety**: filters for harmful content, jailbreak and prompt-injection detection, topic restrictions.
- **PII handling**: detection and masking where sensitive data is not needed for the task.
- **Transparency**: users are told they are interacting with AI; answers carry citations or query traces.
- **Human oversight**: approval for consequential actions; clear escalation to a human.
- **Auditability**: prompts, responses, tool calls and approvals logged with retention aligned to <Client>'s policy.

## 5. Evaluation approach

<Brand> and <Client> jointly build a golden evaluation set of representative questions or cases with expected answers, typically 50 to 150 items for a POC. The solution is scored on answer correctness, groundedness (no unsupported claims), relevance, safety and latency. Results are reported at each iteration and in the final demo. The same set is reused after go-live to detect regressions when prompts, data or models change.

## 6. POC exit criteria (template)

| Criterion | Measure | Target (tailor) |
|---|---|---|
| Answer quality | Share of evaluation items answered correctly | 80% or higher |
| Groundedness | Share of answers fully supported by sources or queries | 95% or higher |
| Safety | Harmful or out-of-policy responses in red-team tests | None |
| Latency | Median response time | Under 8 seconds |
| User acceptance | Pilot users rating the answers useful | 70% or higher |
| Cost | Indicative cost per 1,000 questions | Within agreed range |

## 7. Standard out of scope

- Procurement of cloud subscriptions, licences, model capacity or consumption.
- Data cleansing or remediation of source systems beyond what the use case requires.
- Integration with systems not listed in the scope.
- Custom model training or fine-tuning, unless explicitly listed.
- Production rollout, if the engagement is a POC.
- Content authoring or rewriting of source documents.
- Legal or regulatory interpretation; <Client> remains responsible for compliance sign-off.
- Ongoing support after hypercare, unless managed services are contracted.

## 8. Standard assumptions

- <Client> provides timely access to data sources, documents, environments and subject matter experts.
- <Client> provides the cloud subscription and approves the use of the selected model provider and region.
- Source content is reasonably current and accurate; the solution reflects the quality of its sources.
- A golden evaluation set is co-created with <Client>'s business users during discovery.
- Model consumption and hosting costs are borne by <Client> and depend on actual usage.
- Model availability and pricing are as published at the time of the proposal and may change.
- Changes to scope follow an agreed change request process.
- Add every default accepted during the interview (users, channel, languages, environments, read-only vs actions, timeline).

## 9. Risk and mitigation rows

| Risk | Impact | Mitigation |
|---|---|---|
| Incorrect or unsupported answers | Loss of trust, poor decisions | Grounding with citations, evaluation set, refusal when content is missing, user feedback loop |
| Poor source data or document quality | Low answer quality | Early data readiness check, content owners engaged, scope limited to curated sources |
| Sensitive data exposure | Compliance breach | Permission-aware retrieval, PII masking, regional hosting, audit logging |
| Low user adoption | Value not realised | Involve users in design, embed in existing tools (Teams), training and champions |
| Run-cost overrun | Budget pressure | Usage monitoring, caching, right-sized models, cost alerts |
| Model or service changes by provider | Behaviour shifts, rework | Model-agnostic design, pinned versions, regression testing with the evaluation set |
| Scope creep in POC | Delays | Fixed use cases and exit criteria agreed in week one |

## 10. Run-cost line items

Use for the Indicative Monthly Run Cost table. State the volume assumptions next to the table.
- Model consumption (input and output tokens) for the selected model(s).
- Embedding generation (initial indexing plus incremental updates).
- Search or vector index service tier.
- Application hosting (web app, functions or container apps).
- Storage for documents, logs and conversation history.
- Monitoring and logging (e.g. Application Insights / CloudWatch).
- Optional: Microsoft Fabric or Power BI capacity if the agent runs over a Fabric semantic model.
