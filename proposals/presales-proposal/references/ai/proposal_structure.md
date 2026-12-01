# AI Proposal Structure

Canonical section order for AI proposals. Front matter and company sections follow the chosen brand exactly as in the Data Engineering module (see `../dataeng/proposal_structure.md` sections 1 to 5 and `../shared/boilerplate.md`). Everything from Scope of Work onward is AI-specific and described here.

Text blocks referenced below live in `content_library.md`.

## 1 to 5. Cover, document control, confidentiality, copyright, company introduction
Same as the Data Engineering module for the chosen brand. Cover subtitle examples: "AI Knowledge Assistant for Policy and Procedure Search", "Analytical AI Agent on Microsoft Fabric: Proof of Concept", "AI Readiness Assessment and Use-Case Roadmap". Use "Techno-Commercial Proposal" when commercials are included.

## 6. Scope of Work

### 6.1 Executive Summary
Two to four tailored paragraphs: the client's situation and business driver (C4), the use case(s) in plain language (A1), the delivery shape (A2) with why that shape is right now, then the expected outcome in business terms (time saved, faster answers, fewer manual steps).

### 6.2 Objectives
Five to seven bold-lead bullets tailored to the use case, for example: **Grounded answers from trusted sources**, **Secure, permission-aware access**, **Measurable quality against an agreed evaluation set**, **Seamless access in Teams**, **Production-ready foundation**.

### 6.3 Use Case Definition
A table, one row per use case:
`Use Case | Users | Inputs / Sources | Output / Action | Success Metric`

### 6.4 Scope
Lead sentence, then only the sub-sections that apply:
- **Discovery & Use-Case Refinement**: workshops, user journeys, golden question or test set creation, acceptance criteria.
- **Data & Knowledge Preparation**: source connections, document ingestion, chunking and indexing (RAG), or semantic model readiness (analytical agent), or feature engineering (ML).
- **AI Solution Build**: retrieval and prompt design, agent and tool design, model selection, guardrails. For ML: model training, validation, explainability.
- **Integration & Channels**: Teams, web app, API, existing applications; actions in systems if A7 allows.
- **Security, Privacy & Responsible AI**: identity, access control, content safety, PII handling, audit logging (from `content_library.md`).
- **Evaluation & Testing**: offline evaluation, UAT with real users, red-teaming for misuse (from `content_library.md`).
- **Deployment & LLMOps / MLOps**: environments, CI/CD, monitoring of quality, latency and cost, prompt and model versioning.
- **Training, Change Management & Knowledge Transfer**: admin and user training, adoption support.
- **(Readiness type)** replace the above with: current-state assessment, use-case ideation, prioritization matrix (value vs feasibility), data readiness review, target architecture, roadmap.
- **Out of Scope**: start from the standard list in `content_library.md`, then tailor.
- **Assumptions**: start from the standard list in `content_library.md`, add every default accepted during the interview, then tailor.

## 7. Solution Overview

### 7.1 Solution Approach
Approach paragraph plus the AI guiding-principles table from `content_library.md`.

### 7.2 Solution Architecture
Embed the freshly generated component diagram (AI variant, see `../shared/diagrams.md`). Follow with the numbered request flow (user asks, identity check, retrieval or tool calls, model reasoning, guardrails, response with citations, logging) adapted to the use case type.

### 7.3 Technology Stack
Table: `Layer | Component | Purpose`. Layers usually include Channel, Orchestration / Agent, Models, Retrieval / Knowledge, Data, Security & Identity, Monitoring & Operations.

### 7.4 Security & Responsible AI
Short narrative from `content_library.md`, tailored to A5 and A9.

## 8. Delivery Approach & Timelines
Phased table with RACI columns (Client | Brand). Typical POC phases: Discover (1 week), Build (2 to 3 weeks), Evaluate & Demo (1 week), Recommendations (part of last week). Production adds Harden, UAT, Go-live and Hypercare. Include the RACI legend (R, A, C, I) as in the Data Engineering module.

## 9. Success Criteria & Evaluation
For POCs: the exit criteria table from `content_library.md` (criterion, measure, target). For production: KPIs and how they are measured after go-live.

## 10. Commercials
- **One Time Cost** table: phase, cost type, cost (currency). Include any partner or hyperscaler funding as a deduction.
- **Indicative Monthly Run Cost** table: model consumption, search or vector index, hosting, monitoring (lines from `content_library.md`), with the volume assumptions stated (users, questions per user per day, average tokens).
- **Optional AI Managed Services / AIOps** (monthly): monitoring, prompt and model updates, evaluation reruns, minor enhancements.
- **Payment plan** and terms as in the Data Engineering module.
All figures labelled indicative, subject to confirmation after discovery.

## 11. Risks & Mitigation
Table from `content_library.md`, tailored.

## 12. Conclusion
Short close: thank the client, restate the outcome and the brand's AI and data credentials, invite a discovery workshop as the next step.
