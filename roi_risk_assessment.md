# Olive MVP ROI and risk assessment

**Assessment date:** 2 December 2026
**Scope:** current Streamlit/LangGraph MVP and a controlled 36-month business case

This is a new bottom-up estimate based on the current MVP implementation. It
does not use the previous cost-estimation file. The revenue and savings figures
below are planning assumptions and must be validated during the pilot.

#### ROI

##### Upfront costs

| Cost item | Basis | Estimate |
|---|---:|---:|
| Agent, graph, retrieval, and tool hardening | 90 hours × €80 | €7,200 |
| Streamlit UX, lookbook, attachments, reviewer flow | 35 hours × €70 | €2,450 |
| Catalogue, enrichment setup, and data QA | 24 hours × €60 | €1,440 |
| Evaluation, tracing, privacy, and security checks | 24 hours × €80 | €1,920 |
| Deployment, runbook, and handover | 16 hours × €70 | €1,120 |
| Delivery contingency | 30% of €14,130 subtotal | €4,239 |
| **Total upfront MVP cost** | 189 hours plus contingency | **€18,369** |

For planning, use **€18,600** as the rounded upfront budget. This includes
pilot-ready implementation work but excludes paid marketing, legal advice,
native mobile development, brand acquisition, VAT, and production SLA support.

##### Ongoing costs

| Cost item | Lean/month | Base/month | High/month |
|---|---:|---:|---:|
| EU-capable application hosting | €25 | €50 | €120 |
| Pinecone database | €0 | €20 | €80 |
| OpenAI chat and embeddings | €5 | €25 | €100 |
| Firecrawl enrichment and previews | €0 | €20 | €100 |
| Tavily discovery | €0 | €10 | €80 |
| LangSmith tracing/evaluation | €0 | €20 | €75 |
| Storage, backups, and utilities | €0 | €15 | €60 |
| Human catalogue review and maintenance | €350 | €700 | €1,400 |
| **Total ongoing cost/month** | **€380** | **€860** | **€2,015** |

The base case assumes 250 monthly active shoppers, 500 chat sessions per month,
2–3 model requests per session, 30–50 approved brands, product refreshes every
14 days, and approximately 20 hours of catalogue maintenance per month.

The vendor-cost anchors were checked against current public pricing for
[OpenAI](https://developers.openai.com/api/docs/pricing/),
[Pinecone](https://www.pinecone.io/pricing/),
[Firecrawl](https://www.firecrawl.dev/pricing), and
[Tavily](https://www.tavily.com/pricing). Prices can change and are not vendor
quotes.

##### Quantified business value

The base case treats business value as contribution, not gross merchandise
value. By month 12, it assumes Olive reaches:

| Value source | Month-12 assumption | Monthly value |
|---|---:|---:|
| Brand subscriptions/listings | 30 brands × €40 contribution | €1,200 |
| Attributable product outcomes | 30 outcomes × €40 contribution | €1,200 |
| Manual catalogue effort avoided | 10 hours × €35 | €350 |
| **Steady-state monthly value** |  | **€2,750** |

Value is assumed to ramp gradually: 50% of steady-state value on average in
months 1–12, then 100% in months 13–36. On that basis:

- Value in months 1–12: **€16,500**.
- Value in months 13–36: **€66,000**.
- Value over 36 months: **€82,500**.

These are not observed results. The pilot must validate product clicks,
attributable outcomes, brand willingness to pay, and the actual hours saved.

##### ROI for 12 and 36 months

Formula:

```text
ROI = (Net Benefit / Total Cost) × 100
Net Benefit = Total Business Value − Total Cost
```

| Horizon | Business value | Total cost | Net benefit | ROI |
|---|---:|---:|---:|---:|
| 12 months | €16,500 | €28,920 (€18,600 + 12 × €860) | -€12,420 | **-42.9%** |
| 36 months | €82,500 | €49,560 (€18,600 + 36 × €860) | €32,940 | **66.5%** |

The model indicates that the MVP is unlikely to recover its investment within
12 months under the base assumptions, but could become attractive over 36
months if the brand-revenue and attributable-outcome assumptions are achieved.

##### Assumptions table

| Assumption | Base value | Validation method |
|---|---:|---|
| Pilot duration | 3 months | Pilot calendar |
| Approved brands at launch | 30–50 | Reviewer catalogue |
| Monthly active shoppers | 250 | Streamlit analytics |
| Chat sessions per shopper/month | 2 | Session logs |
| Sessions/month | 500 | Session logs |
| Model requests/session | 2–3 | LangSmith traces |
| Product refresh interval | 14 days | `scraped_at` metadata |
| Paying/listed brands at month 12 | 30 | Signed offers or subscriptions |
| Contribution per paying brand/month | €40 | Pricing test and invoices |
| Attributable outcomes/month at steady state | 30 | UTM/referral attribution |
| Contribution per outcome | €40 | Partner economics |
| Catalogue effort avoided/month | 10 hours | Reviewer time study |
| Review labour rate | €35/hour | Internal cost assumption |
| Ongoing base cost | €860/month | Provider invoices and payroll |
| Upfront cost | €18,600 | Time tracking and invoices |

##### Break-even note

The base-case 12-month cost is €28,920. At steady-state net monthly value of
€2,750 − €860 = **€1,890**, the remaining €12,420 after the first year is
recovered in approximately **6.6 additional months**. Base-case break-even is
therefore around **month 19**.

If contribution per product outcome falls, the break-even point moves later.
The business should not scale on engagement alone; it needs evidence of
contribution margin, brand willingness to pay, or measurable labour savings.

## Risk assessment

| Risk | Likelihood | Impact | Rating | Control |
|---|---|---|---|---|
| Low recommendation relevance | Medium | High | High | Label test queries and track top-five relevance before expansion. |
| Invented or stale product facts | Medium | High | High | Ground replies in metadata, retain source URLs, track `scraped_at`, and spot-check results. |
| Firecrawl/site failures | High | Medium | High | Run enrichment outside chat, keep last-known products, cap retries, and record errors. |
| Provider outage or rate limit | Medium | High | High | Use local retrieval fallback, bounded retries, and degraded-mode messaging. |
| API spend exceeds plan | Medium | Medium | Medium | Cap tokens, refresh frequency, discovery calls, and provider budgets. |
| Human review exceeds capacity | High | Medium | High | Measure minutes per candidate and pause discovery expansion when queues grow. |
| SQLite/in-process state does not scale | Medium | High | High | Move to durable managed storage and persistent checkpoints before wider rollout. |
| Privacy or EU processing gap | Medium | High | High | Minimize photo retention, document processors/regions, and complete privacy review. |
| No validated monetization | High | High | High | Test subscriptions, referrals, and attributable outcomes during the pilot. |

## Pilot gates

Start the pilot only when recommendation grounding, Pinecone/local fallback,
enrichment isolation, cost telemetry, data retention, and provider-region
controls are tested.

Continue after the pilot only if relevance and trust improve, operating cost
remains near the €860 base case or has a justified revenue offset, reviewer
workload is sustainable, and there is a credible path to approximately €7,060
monthly contribution at the next stage.

Stop or redesign if costs exceed the high case for two consecutive months,
catalogue quality materially degrades, reviewer capacity is exceeded, no
commercial signal appears by pilot end, or privacy requirements remain open.

## Assessment conclusion

Approve a controlled MVP pilot with a **€25,000 maximum envelope**, not a
production-scale rollout. Under the stated assumptions, the 12-month ROI is
negative and the 36-month ROI is positive. The pilot's purpose is to replace
those assumptions with measured data before committing to long-term expansion.
