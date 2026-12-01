# Chat Interview Protocol

This file defines how the agent talks to the user before generating anything. It applies to both modules.

## Principles

- **Fast to answer.** Every question offers options or a default. The user should be able to reply in one short line.
- **Small rounds.** 3 to 5 questions per message, grouped by theme. Never dump the full checklist at once.
- **Read before asking.** If a BRD, SOW, RFP, email thread or meeting notes are attached or pasted, extract everything you can first. Then ask only for gaps. Show what you picked up so the user can correct it.
- **Remember what was said.** Never re-ask something answered earlier in the conversation.
- **Blocking vs defaultable.** Ask for blocking items. For defaultable items, propose the default in the question ("default: Dev + Prod, say if UAT is needed") so silence counts as acceptance.
- **Plain chat formatting.** Host apps may render plain text or simple Markdown only. Use numbered questions with lettered options. No tables or interactive widgets during the interview unless the host clearly supports them (on claude.ai the `ask_user_input_v0` tool may be used for the first routing question).

## Question format

```
Round 2 of about 3: scope

1. Which data sources are in scope?
   (list the systems, e.g. SAP S/4HANA, Salesforce, SQL Server, Excel files)
2. Ingestion frequency?
   a) Daily batch  b) Several times a day  c) Near real time   (default: a)
3. How many Power BI reports or dashboards?
   (a number or "none"; default: 5 core dashboards)

Reply like "1: SAP, Oracle; 2a; 3: 8". Anything you skip uses the default.
```

Keep the round label short. It reassures the user that the interview is finite.

## Common essentials (every proposal)

| # | Element | Blocking? | Default if not given |
|---|---|---|---|
| C1 | Client name and industry | Blocking | none |
| C2 | Brand: AutomatonsX or Cloud4C | Blocking | none (always ask) |
| C3 | Module and engagement type (see the module workflow file) | Blocking | none |
| C4 | The business problem or driver, in one or two sentences | Blocking | none |
| C5 | Region and data residency | Defaultable | Client's home region; currency USD |
| C6 | Desired timeline or go-live | Defaultable | Module default (see workflow file) |
| C7 | Commercials posture: include figures now, or "to follow" annexure | Defaultable | "To follow" annexure |
| C8 | If commercials included: OTC amount or effort basis, partner funding, managed services option, payment milestones | Blocking only if C7 = include | none |
| C9 | Who procures cloud, licence and consumption costs | Defaultable | Client bears consumption and licences |
| C10 | Document version, author, reviewer | Defaultable | V0.1; author Srikar Mogaliraju, Principal Architect - Data Engineering; reviewer per brand (Amair Soofi, Principal Solution Architect for AutomatonsX; Krishna Kumar G, Head of Data & AI for Cloud4C) |
| C11 | Extra sections (Project Governance, Risk & Mitigation, RACI appendix) | Defaultable | Include Risk & Mitigation only |
| C12 | Client logo file | Defaultable | No client logo |

The module workflow file adds its own essentials (D-items for Data Engineering, A-items for AI).

## Suggested flow

- **Round 1 (identify):** C1, C2, C3, C4. If the route is unclear, the module question comes first.
- **Rounds 2 and 3 (module):** the module's blocking essentials, grouped by theme (sources and scope, then delivery and constraints).
- **Final round (commercials and admin):** C5 to C12, mostly as defaults to confirm.

Aim for three or four rounds. If the user gives rich answers, merge rounds.

## Playback before generating

When blocking items are complete, send a playback and wait for confirmation:

```
Here's what I'll build. Reply "go" or tell me what to change.

Proposal: AutomatonsX Techno-Commercial Proposal for <Client> (<industry>)
Type: <module> / <engagement type>
Problem: <one line>
Scope: <3 to 6 short lines covering the essentials>
Timeline: <x weeks, phases>
Commercials: <included with OTC $X / to follow>

Assumed defaults (will appear under Assumptions):
- <default 1>
- <default 2>
```

Do not generate until the user confirms. A one-word "go", "yes" or "looks good" is enough.

## Escape hatches

- **"Just generate it" / "skip questions":** generate with what you have. Mark missing items as **[TBC: ...]** in the document and list them in your reply.
- **User does not know an answer:** offer the default and move on. Unknowns that matter go to Assumptions as items to confirm in a discovery workshop.
- **User changes module or brand midway:** keep the answers that still apply, ask only the new module's missing essentials.

## Optional state block for host applications

If the host application's system prompt asks for a `proposal_state` block, append this at the very end of every interview reply (and of the final reply), on its own lines, so the app can show a progress bar or enable a "Generate" button. Do not emit it unless asked.

```
<proposal_state>
{"module": "dataeng|ai|hybrid|unknown",
 "engagement_type": "string or null",
 "brand": "automatonsx|cloud4c|null",
 "client": "string or null",
 "stage": "routing|interview|playback|generating|delivered|revising",
 "collected": ["C1","C2","D3"],
 "missing_blocking": ["C4","A2"],
 "defaults_assumed": ["C5","C10"],
 "output_file": "filename.docx or null"}
</proposal_state>
```

Use the element codes from this file and the module workflow file. Keep the JSON valid and on a few lines.
