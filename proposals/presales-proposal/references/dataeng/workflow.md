# Data Engineering & Analytics Module

Use for data platform, lakehouse, warehouse, ETL/ELT, migration, BI and governance proposals. This module was derived from the standalone `dataeng-proposal` skill and keeps its structure, boilerplate and builder.

## Engagement types (element C3)

- **Greenfield implementation**: net-new data platform (e.g. "implement a Fabric data lake from scratch").
- **Migration**: moving from one technology or platform to another (Synapse to Fabric, on-prem DW to cloud, cloud to cloud, vendor transition). Always needs a service-mapping matrix and an inventory (see `migration.md`).
- **Assessment & completion**: an existing implementation needs review, stabilization and finishing (vendor handover, incomplete Gold layer, reconciliation gaps). Two phases: rapid time-boxed assessment, then completion.
- **Governance-only (Purview)**: catalog, classification, lineage and glossary on an existing estate (see `purview.md`).

Hybrids are common (greenfield plus Purview). Combine the essentials and scope blocks.

## Module essentials

### All data engagements
| # | Element | Blocking? | Default |
|---|---|---|---|
| D1 | Target technologies (Fabric, OneLake, Power BI, Databricks, Synapse, Purview, AWS) | Blocking | none |
| D2 | Data governance in scope? Can Purview be used? | Defaultable | Basic RBAC only; Purview out of scope |
| D3 | BRD / SOW / requirements document available? | Defaultable | No document; use the brief below |

### Greenfield (no BRD, gather a brief)
| # | Element | Blocking? | Default |
|---|---|---|---|
| D4 | Data sources and approximate object or table counts per source | Blocking | none |
| D5 | Data volume (initial and growth) | Defaultable | Under 1 TB initial, moderate growth |
| D6 | Ingestion cadence (batch, incremental, CDC, near real time) | Defaultable | Daily incremental batch |
| D7 | Consumption: number of Power BI reports, semantic models, Copilot, self-service | Blocking | none |
| D8 | Medallion scope: full Bronze/Silver/Gold or Bronze-only foundation with curation deferred | Defaultable | Full Bronze/Silver/Gold |
| D9 | Environments | Defaultable | Dev and Prod |

### Migration
| # | Element | Blocking? | Default |
|---|---|---|---|
| D10 | Source technology and target technology | Blocking | none |
| D11 | Inventory: pipelines, notebooks, tables/objects, stored procedures, reports/datasets, linked services | Blocking (approximate counts are fine) | none |
| D12 | Re-platform vs refactor vs re-architect stance | Defaultable | Re-platform (lift and improve) |
| D13 | Cutover and parallel run expectations, reconciliation, downtime tolerance | Defaultable | 2 week parallel run, row-count and aggregate reconciliation |

### Assessment & completion
| # | Element | Blocking? | Default |
|---|---|---|---|
| D14 | What is built vs incomplete per layer | Blocking | none |
| D15 | Known pain points (performance, reconciliation, vendor support, tech debt) | Blocking | none |
| D16 | Phase 1 as time-boxed assessment with Phase 2 scoped after | Defaultable | Yes, 2 to 3 week assessment |

### Governance-only (Purview)
| # | Element | Blocking? | Default |
|---|---|---|---|
| D17 | Estate to govern (pipelines, ADLS, SQL pools, Power BI, counts) | Blocking | none |
| D18 | Purview capabilities in scope (Data Map, classification, lineage, glossary, sensitivity labels, insights) | Defaultable | Data Map, classification, lineage, glossary |
| D19 | Licensing dependencies (M365 E5 / AIP P2 for auto-labelling) and who provides them | Defaultable | Client provides |

Module default timeline (C6): greenfield 12 to 16 weeks, migration 8 to 14 weeks depending on inventory, assessment 2 to 3 weeks plus completion, Purview 6 to 8 weeks.

## Suggested rounds
- Round 2: D1, D3, plus the first blocking items of the engagement type (D4 and D7, or D10 and D11, or D14 and D15, or D17).
- Round 3: remaining defaultable items as a confirm list, plus D2.

## Drafting
- Section order and writing guidance: `proposal_structure.md`.
- Migration matrix and inventory tables: `migration.md`.
- Purview capability blocks, scan rule sets, licensing assumptions: `purview.md`.
- Company boilerplate: `../shared/boilerplate.md`. The guiding-principles table and the medallion layer descriptions in the Cloud4C set are brand-neutral and may be reused for AutomatonsX.
- Reference and logical architecture: reuse `assets/reference_architecture.png` and `assets/logical_architecture.png`. Component architecture: generate fresh (see `../shared/diagrams.md`).
- Mention AXConnect as the ingestion mechanism when SAP is a source and the client uses it.

## Research checklist (when a search tool is available)
- Fabric capacity SKUs and pricing, the F64 free-viewer threshold, PAYG vs reserved.
- Purview Data Map vs Information Protection licensing.
- Unfamiliar source systems and how their data is typically extracted.
- Use learn.microsoft.com and the Azure pricing pages as the authority.
