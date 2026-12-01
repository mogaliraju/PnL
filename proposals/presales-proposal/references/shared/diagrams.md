# Architecture Diagrams

Three diagrams appear in Solution Overview:

1. **Reference Architecture** - reuse `assets/reference_architecture.png` as-is.
2. **Logical Architecture** - reuse `assets/logical_architecture.png` as-is.
3. **Component Architecture & Data Flow** - **generate fresh per project** from the intake inputs.

## Generating the component diagram

The component diagram shows the actual data flow for *this* client: the real source systems on the left, the ingestion mechanism, OneLake + medallion layers (or Bronze-only), the transformation engines plus the consumption targets on the right, with supporting services (Active Directory, Monitor, Key Vault, Purview) underneath.

Use `scripts/gen_component_diagram.py` to render a clean SVG → PNG. It takes a JSON spec describing the boxes and renders the Cloud4C-style "To be Component Architecture" layout (matching the Fabric component diagrams in the reference proposals).

```bash
cd <skill-dir>
python scripts/gen_component_diagram.py diagram_spec.json /mnt/user-data/outputs/_assets/component_arch.png
```

### diagram_spec.json schema
```json
{
  "title": "To-Be Component Architecture",
  "sources": ["SAP S/4HANA", "Oracle", "REST APIs", "Salesforce", "Excel / Files"],
  "ingestion": "AXConnect + Dataflow Gen2 & Pipelines",
  "layers": ["Landing Zone", "Bronze", "Silver", "Gold / Star Schema"],
  "engines": ["Synapse / Spark Engineering"],
  "consumption": ["Power BI Reports", "Excel Reports"],
  "orchestration": "Orchestration using Data Factory",
  "supporting": ["Active Directory", "Monitor", "Key Vault", "Purview"],
  "platform_label": "Microsoft Fabric"
}
```

Field guidance:
- **sources** - the actual systems from intake. Keep labels short.
- **ingestion** - the mechanism (AXConnect for SAP, Dataflow Gen2, Data Factory copy, REST connectors). Mention AXConnect when SAP is a source and the client uses it.
- **layers** - the medallion layers actually built. For a Bronze-only/archive foundation, use `["Landing Zone", "Bronze", "Archive Zone"]` and label Silver/Gold as future in the prose, not the diagram.
- **engines** - transformation engines (Synapse/Spark notebooks, Dataflows).
- **consumption** - Power BI, Excel, downstream systems, REST API - only what's in scope.
- **supporting** - the Azure-native services row.

After rendering, verify the PNG visually (view it) before embedding. Embed it in §7.3 and reference the numbered flow in the prose.

## Fallback
If the Python renderer is unavailable, build the SVG by hand following the same left-to-right layout (Sources → Ingestion → Fabric workspace box containing OneLake + Landing/Bronze/Silver/Gold + engines → Consumption; Orchestration band below; supporting-services row at the bottom), then convert with:
```bash
python -c "import cairosvg; cairosvg.svg2png(url='component_arch.svg', write_to='component_arch.png', scale=2)"
```
or rsvg-convert / Inkscape if cairosvg is unavailable. Keep colors in the Cloud4C palette: Fabric navy `#15124B` boxes, blue `#0B63CE` arrows/labels, white background.

## Optional label fields (added for the parent skill)

These fields default to the data lakehouse wording, so existing specs render unchanged:
- `workspace_suffix`: text after `platform_label` in the big box title (default " Workspace").
- `storage_label`: grey line under the box title (default "OneLake (unified storage)"; set "" to hide).
- `layers_note`: grey note under the layer boxes (default "Lakehouse (Delta)"; set "" to hide).
- `sources_heading`: heading over the left column (default "Source Systems").

## AI architecture examples

The same left-to-right layout works for AI solutions: sources on the left, an ingestion or trigger step, the AI platform box with up to four processing stages, channels on the right and the security row at the bottom.

Knowledge assistant (RAG) on Azure:
```json
{
  "title": "Solution Architecture: AI Knowledge Assistant",
  "sources_heading": "Knowledge Sources",
  "sources": ["SharePoint", "Policy PDFs", "Confluence", "ServiceNow KB"],
  "ingestion": "Ingestion & Chunking Pipeline",
  "platform_label": "Azure AI Foundry",
  "workspace_suffix": "",
  "storage_label": "Hybrid keyword + vector index",
  "layers": ["Search Index", "Retrieval", "LLM Answer + Citations", "Guardrails"],
  "layers_note": "Retrieval-augmented generation",
  "engines": ["Prompt & Agent Orchestration"],
  "consumption": ["Microsoft Teams", "Web App"],
  "orchestration": "Evaluation, monitoring and prompt versioning",
  "supporting": ["Entra ID", "Key Vault", "Content Safety", "App Insights"]
}
```

Analytical AI agent over Fabric:
```json
{
  "title": "Solution Architecture: Analytical AI Agent",
  "sources_heading": "Governed Data",
  "sources": ["Gold Lakehouse", "Semantic Model", "Business Glossary"],
  "ingestion": "Semantic Layer & Metadata",
  "platform_label": "Microsoft Fabric",
  "workspace_suffix": " + AI Agent",
  "storage_label": "OneLake (unified storage)",
  "layers": ["Question Understanding", "Query Generation", "Execution (RLS)", "Answer & Explanation"],
  "layers_note": "Agent reasons over trusted measures",
  "engines": ["LLM (Azure AI Foundry)"],
  "consumption": ["Microsoft Teams", "Power BI", "Web App"],
  "orchestration": "Query logging, evaluation and cost monitoring",
  "supporting": ["Entra ID", "Purview", "Key Vault", "Monitor"]
}
```

For agentic automation use stages like ["Trigger & Intake", "Planner Agent", "Tool Calls", "Human Approval"]; for document intelligence ["OCR & Layout", "LLM Extraction", "Validation Rules", "Reviewer Queue"]; for predictive ML ["Feature Store", "Model Training", "Model Registry", "Batch Scoring"].
