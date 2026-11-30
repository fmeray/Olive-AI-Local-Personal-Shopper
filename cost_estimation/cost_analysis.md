# Olive MVP cost analysis

## Scope

This estimate covers the first usable Olive MVP:

- a Streamlit chat application in German and English;
- semantic search over approximately 30–50 approved German fashion brands;
- OpenAI chat and embedding calls;
- Pinecone vector storage;
- Tavily web discovery when the approved catalogue is insufficient;
- a lightweight reviewer workflow and LangSmith tracing/evaluation;
- deployment, monitoring, and a small pilot.

It does not include salaries, legal advice, paid marketing, brand acquisition, VAT, a production SLA, a native mobile app, or a full automated onboarding/discovery system. The existing n8n workflow is treated as a prototype and is not priced as a separate production service.

## Planning assumptions

These are budgeting assumptions for a pilot, not confirmed vendor prices. Replace them with current quotes before committing spend.

| Assumption | Planning value |
|---|---:|
| MVP build period | 6 weeks |
| Initial approved catalogue | 30–50 brands |
| Pilot duration | 3 months |
| Monthly active shoppers during pilot | 500 |
| Chat sessions per active shopper/month | 4 |
| Average model requests per session | 2 |
| Discovery runs/month | 4 |
| Candidates reviewed per discovery run | 50 |
| Images retained | 0 by default |
| Hosting requirement | EU region, to be verified before launch |

The usage assumptions imply approximately 2,000 chat sessions and 4,000 model requests per month. Actual usage should be measured after the first pilot month.

## One-time implementation estimate

| Work package | Low (€) | Expected (€) | High (€) | Notes |
|---|---:|---:|---:|---|
| Product and conversation design | 1,200 | 2,000 | 3,500 | Requirements, prompts, no-match behaviour, German/English copy. |
| Core app and search integration | 3,000 | 5,000 | 8,000 | Streamlit, Pinecone, OpenAI, metadata filters, session state. |
| Catalogue preparation and reviewer flow | 1,500 | 2,500 | 4,000 | Initial profiles, evidence fields, approval/rejection workflow. |
| Discovery and web-search integration | 1,000 | 2,000 | 3,500 | Tavily query caps, source URLs, candidate queue. |
| Evaluation and observability | 1,000 | 2,000 | 3,500 | LangSmith traces, relevance/no-invention tests, cost metrics. |
| Privacy, deployment, and handover | 1,200 | 2,000 | 4,000 | EU hosting check, secrets, retention notes, runbook. |
| Contingency (15%) | 1,335 | 2,325 | 3,975 | Integration, data-cleaning, and scope uncertainty. |
| **Estimated one-time total** | **10,235** | **17,825** | **30,475** | Excludes VAT and ongoing vendor usage. |

If work is performed internally, the labour rows can be replaced by staff time. At an illustrative blended rate of €75/hour, the expected implementation estimate represents roughly 207 hours before contingency.

## Recurring pilot estimate

| Cost item | Lean / month (€) | Expected / month (€) | Growth / month (€) | Notes |
|---|---:|---:|---:|---|
| Application hosting | 25 | 100 | 300 | EU-capable hosting; verify region and service limits. |
| Database / vector store | 0 | 50 | 200 | Depends on Pinecone plan and production requirements. |
| LLM and embeddings | 25 | 150 | 600 | Usage-dependent; keep prompt caching and token caps enabled. |
| Web discovery API | 0 | 100 | 500 | Depends on query volume and provider plan. |
| Tracing and evaluation | 0 | 50 | 200 | Pilot usage may fit a free tier; verify retention and EU settings. |
| Email, domain, and operational tools | 25 | 75 | 200 | Domain, alerts, support mailbox, and small utilities. |
| Human review / catalogue maintenance | 300 | 750 | 2,000 | The largest variable cost; assumes €25/hour equivalent. |
| **Estimated recurring total** | **375** | **1,275** | **4,000** | Before VAT and exceptional support. |

## Three-month pilot budget

| Scenario | One-time (€) | 3 months recurring (€) | Pilot total (€) |
|---|---:|---:|---:|
| Lean | 10,235 | 1,125 | **11,360** |
| Expected | 17,825 | 3,825 | **21,650** |
| Growth | 30,475 | 12,000 | **42,475** |

The expected scenario is the working planning budget. A reasonable approval ceiling is €25,000 for the three-month pilot, leaving room for usage growth and additional catalogue review.

## Cost controls

- Cap model context, output tokens, and retries; cache stable prompt sections.
- Search Pinecone first and call Tavily only for weak or current-collection requests.
- Cap discovery queries per run and record cost per approved brand.
- Do not store shopper photos; use text-only traces unless a later privacy review approves another design.
- Track cost per chat, cost per approved brand, approval rate by source, and monthly active users.
- Stop or redesign a feature if its measured cost exceeds the relevant threshold for two consecutive weeks.

## Exclusions and decisions required

The estimate does not yet settle the OpenAI chat/vision model, database plan, hosting provider, retention period, or whether Exa and Cohere are included. These decisions can materially change the recurring range. Confirm them before procurement and update this file with dated vendor quotes.
