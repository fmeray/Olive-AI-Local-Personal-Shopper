# Olive MVP timeline analysis

## Delivery target

The recommended delivery target is a six-week MVP followed by a three-month pilot. The plan follows the existing Olive build order and keeps the cut line at a demonstrable text-search product with evaluation and basic discovery.

## Six-week implementation plan

| Week | Focus | Outputs | Exit criteria |
|---|---|---|---|
| 1 | Foundations and decisions | Confirm EU hosting/data-residency requirements, provider accounts, Pinecone schema, secrets, initial success metrics, and 30–50-brand seed plan. | Development environment runs; no secrets committed; model and index settings documented. |
| 2 | Catalogue and core retrieval | Clean seed data, create embeddings, load the approved index, add city/category/price metadata, and implement grounded retrieval. | Representative test queries return relevant approved brands with source metadata. |
| 3 | Chat experience | Build Streamlit chat, German/English responses, clarification questions, budget handling, no-match behaviour, and session state. | End-to-end text chat works for the defined use cases without invented brands. |
| 4 | Review workflow and evaluation | Add reviewer approve/reject/edit flow, LangSmith tracing, relevance and no-invention test cases, and cost/latency instrumentation. | Reviewer can change catalogue status; baseline evaluation results are recorded. |
| 5 | Lean discovery | Add Tavily fallback, query caps, evidence URLs, candidate queue, and approval metrics. | Discovery produces reviewable candidates and does not bypass approval. |
| 6 | Hardening and pilot release | Security/privacy review, deployment, error handling, documentation, demo dataset, and stakeholder walkthrough. | Pilot release is deployed in the approved region and rollback/runbook steps are tested. |

## Pilot timeline

| Period | Activity | Measurement |
|---|---|---|
| Pilot weeks 1–2 | Invite a small test group; fix retrieval, language, and session issues. | Top-five relevance, no-invention rate, latency, cost per chat. |
| Pilot weeks 3–6 | Expand usage and run weekly discovery/review cycles. | Approved candidates per run, approval rate by source, catalogue coverage. |
| Pilot weeks 7–10 | Tune prompts, metadata, query caps, and reviewer process. | Repeat-use rate, no-match rate, reviewer time per candidate, monthly spend. |
| Pilot weeks 11–12 | Evaluate continuation, cut, or scale decision. | Outcome against success thresholds and expected pilot budget. |

## Cut line and optional work

If the schedule slips, stop after Week 4: the team still has a usable text-search MVP with an evaluation baseline. Week 5 discovery is the next priority. Photo upload, Exa secondary discovery, and Cohere fallback should be treated as optional work after the baseline is stable; they are not prerequisites for the pilot.

## Dependencies and critical path

The critical path is:

`provider and region decisions → catalogue quality → embeddings/index → grounded chat → evaluation → deployment`

The following can run in parallel after the schema is agreed:

- Streamlit interface and prompt copy;
- evidence-ledger preparation;
- evaluation dataset and evaluator design;
- deployment configuration and privacy documentation.

The timeline assumes timely access to provider accounts, a usable 30–50-brand seed, and one decision-maker available for review. Delays in catalogue qualification or hosting-region verification are the most likely causes of schedule slip.

## Resourcing assumption

The expected plan assumes one technical builder, one part-time product/research reviewer, and access to a privacy or legal reviewer for a short pre-pilot check. The cost estimate assumes approximately 207 implementation hours before contingency; redistribute work by role if the team differs.

## Go/no-go review

At the end of Week 6, proceed to pilot only if:

- recommendations are grounded in approved records;
- the no-match path does not invent brands or unsupported claims;
- provider region, retention, and data-processing assumptions are documented;
- cost per chat and discovery cost are measurable;
- a reviewer can remove or correct a catalogue record;
- the expected monthly operating cost remains within the approved ceiling.

At the end of the pilot, continue only if relevance, trust, review workload, and cost are acceptable together. Strong usage alone is not sufficient if catalogue quality or privacy controls are failing.
