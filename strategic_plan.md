# Olive Strategic Plan

**Planning horizon:** 12–36 months
**Product:** bilingual, local-fashion personal shopper for independent German brands
**Planning status:** MVP commercialisation hypothesis
**Owner:** Olive product lead

Olive should move from a technically credible proof of concept to a measured
pilot before committing to full deployment. The product’s core promise is:

> Help shoppers discover relevant local fashion products while giving
> independent brands a measurable, low-effort discovery channel.

The current MVP supports grounded product retrieval, conversational
recommendations, optional outfit context, direct product links, Pinecone
catalogue enrichment, and reviewer-controlled refreshes. It is not yet a
marketplace, payment system, or automated sales attribution platform.

## 1. Strategic choices

### Initial beachhead

Start with independent fashion and accessory brands in one or two German cities,
with Berlin as the first operating market. A narrow geography keeps catalogue
freshness, brand onboarding, local relevance, and partner support manageable.

### Primary customer and user

- **Economic buyer:** independent brands, local retail collectives, concept
  stores, and city fashion/tourism organisations.
- **End user:** shoppers looking for distinctive local products and styling help.
- **Operational buyer:** a brand or collective that wants discovery and referral
  data without building its own AI assistant.

### Differentiator

Olive combines local discovery with a conversational stylist and a curated,
source-grounded catalogue. The differentiator is not generic chatbot novelty;
it is trusted local relevance, current product links, transparent catalogue
provenance, and a lower onboarding burden for small brands.

### Strategic constraint

Do not scale catalogue breadth faster than product freshness, recommendation
quality, privacy controls, and partner support. Product enrichment runs outside
the customer chat path and remains reviewer-controlled until error rates and
operational workload are understood.

## 2. Phases, timeline, and milestones

| Phase | Timing | Objective | Exit decision |
|---|---:|---|---|
| POC | Weeks 0–4 | Prove grounded recommendations and an end-to-end brand/product flow | Proceed to pilot only if core quality, privacy, and operating controls pass |
| Pilot | Months 2–4 | Validate repeat usage, brand value, catalogue operations, and willingness to pay | Proceed to full deployment only if the greenlight gates below are met |
| Full deployment | Months 5–12 | Operate a reliable paid product in the initial market and add repeatable onboarding | Scale selectively after unit economics and support capacity are positive |
| Optional scale | Months 13–36 | Expand cities, partners, and integrations without losing quality | Invest by city/channel cohort, not by aggregate user growth alone |

### POC: weeks 0–4

**Milestones**

1. Freeze the MVP intended purpose, privacy boundaries, and AI disclosure.
2. Load an initial catalogue of 30–50 approved brands and at least 300 usable
   product records where available.
3. Run a labelled evaluation set covering language, city, category, budget,
   stale-price, missing-image, and no-match requests.
4. Validate product-first retrieval, brand fallback, deterministic enrichment,
   and reviewer rollback procedures.
5. Instrument sessions, recommendation clicks, failed searches, provider cost,
   enrichment duration, and reviewer minutes.
6. Recruit 10–20 test shoppers and 5–10 participating brands.

**POC exit:** the team can demonstrate useful, source-grounded recommendations,
the catalogue can be refreshed without blocking chat, and no unresolved
critical privacy or security issue remains.

### Pilot: months 2–4

Run a controlled pilot with 30–50 brands, 100–250 monthly active shoppers, and
one clearly defined geography. Use invitation links or partner communities so
the team can observe users and obtain consent for feedback.

**Milestones**

- Month 2: baseline release, partner onboarding, and event instrumentation.
- Month 3: first pricing/referral experiments, catalogue-quality review, and
  weekly customer interviews.
- Month 4: cohort analysis, unit economics, privacy review, and go/no-go board.

The pilot must test the business model, not only whether people enjoy chatting.
Every partner should have a trackable product link or another agreed outcome
signal, while the product continues to work without requiring checkout
ownership.

### Full deployment: months 5–12

Deploy for the initial market after the pilot gate is met. Establish a paid
brand offer, an onboarding SLA, scheduled catalogue refreshes, monitored
provider budgets, documented support, and a release approval process.

**Milestones**

- Months 5–6: convert pilot brands, publish the first case study, and establish
  monthly reporting.
- Months 7–9: add a second acquisition channel or adjacent city only if the
  first cohort meets retention, quality, and contribution targets.
- Months 10–12: review 12-month unit economics, renewals, catalogue workload,
  and the business case for scale.

### Optional scale: months 13–36

Scale by repeatable city/partner cohorts. Add integrations such as merchant
feeds, referral attribution, retailer CRM, or hosted brand assistants only when
they reduce operating effort or improve measurable conversion. Defer a
multi-sided marketplace, payments, or automated personal profiling until a new
compliance and operating assessment is approved.

## 3. Go-to-market

### Buyers and use cases

| Buyer | Pain | Olive offer | Proof required |
|---|---|---|---|
| Independent brand | Low discovery and limited digital marketing capacity | Managed local catalogue presence and qualified product referrals | Clicks, enquiries, attributed outcomes, and catalogue effort saved |
| Brand collective / concept store | Fragmented inventory and no shared discovery layer | Curated multi-brand local stylist and shared campaign page | Shopper engagement and partner-level reporting |
| City fashion/tourism organisation | Wants local economic activity and discoverable independent brands | Local fashion discovery experience for campaigns or visitor journeys | Participating brands, usage, referrals, and geographic reach |
| Consumer | Too many generic results and poor local relevance | Conversational stylist with current product links and optional image context | Recommendation relevance, trust, repeat use, and clicks |

### Acquisition channels

1. **Founder-led partner sales:** recruit a small set of respected local brands
   and use their feedback to improve the product.
2. **Brand collectives and events:** launch through concept stores, fashion
   weeks, markets, and local creative networks.
3. **Partner-owned links:** give each brand a trackable landing link or QR code
   so acquisition and referrals can be measured.
4. **Editorial/content:** publish local styling stories and product roundups,
   with clear source links and no unsupported product claims.
5. **Consumer referrals:** test a lightweight shareable lookbook only after
   recommendation quality and privacy controls are stable.

Paid acquisition should wait until the pilot shows repeat usage and positive
contribution per cohort. Buying traffic before catalogue-market fit would make
the economics and product quality harder to diagnose.

### Initial pricing hypothesis

Use a simple hybrid model and test prices during the pilot:

- **Starter listing:** €29–€49 per brand per month for a verified catalogue
  presence and basic reporting.
- **Managed partner:** €79–€149 per brand per month for enrichment monitoring,
  campaign placement, and monthly performance reporting.
- **Performance option:** negotiated referral or qualified-outcome fee, with
  attribution rules agreed before launch.
- **Consumer access:** free during POC and pilot; do not introduce a consumer
  subscription until repeat usage demonstrates a clear premium benefit.

These are test prices, not validated market rates. The pilot should test at
least two price points and record conversion, churn, support time, and partner
contribution margin. Avoid selling guaranteed sales or “AI stylist” output as a
substitute for human retail advice.

## 4. Stakeholder communication plan

| Stakeholder | Message | Cadence | Owner | Evidence / channel |
|---|---|---|---|---|
| Pilot shoppers | Olive is an AI assistant; recommendations are catalogue-grounded but not guaranteed; users control what they share | At first use; monthly feedback prompt | Product | In-app notice, privacy notice, feedback form |
| Participating brands | What data is listed, how refreshes work, how links are measured, and how to correct/remove products | Onboarding, weekly pilot update, monthly report | Partnerships | Onboarding pack, dashboard/email, review call |
| Reviewers / operations | Queue status, enrichment failures, stale products, escalation rules, and workload | Daily during pilot; weekly thereafter | Operations | Reviewer drawer, runbook, incident channel |
| Engineering | Quality, latency, provider spend, failures, security, and release changes | Weekly; immediate for incidents | Engineering lead | Metrics review, LangSmith, issue tracker |
| Privacy/legal | Data flows, vendor regions, rights requests, DPIA, AI Act boundaries, and material changes | Before launch; monthly pilot review; every material change | Product lead | Compliance files, change record, risk review |
| Sponsors/investors | Validated adoption, partner revenue, contribution margin, risks, and next gate | End of each phase; monthly during pilot | Founder/product lead | One-page scorecard and decision memo |
| Channel partners | Audience fit, campaign dates, tracking, brand participation, and content approvals | Campaign planning and post-campaign | Partnerships | Campaign brief and retrospective |

### Incident communication

For a privacy, security, materially incorrect price, harmful recommendation, or
provider outage: contain first, disable the affected feature or catalogue
source, record the incident, notify the responsible owner, and communicate to
affected partners/users when required. Do not wait for the next scheduled
report. The incident record should include cause, affected scope, correction,
and prevention action.

## 5. KPIs and phase gates

### KPI definitions

- **Recommendation relevance:** percentage of sampled top-five results judged
  relevant by a blinded reviewer against the request.
- **Groundedness:** percentage of sampled claims supported by current catalogue
  metadata and source URL.
- **Product click-through rate:** product-detail or brand-site clicks divided by
  sessions with at least one recommendation.
- **Activation:** new users who complete one recommendation interaction and open
  at least one product.
- **Repeat use:** activated users returning within 30 days.
- **Brand conversion:** pilot brands that renew or pay after the trial.
- **Attributable contribution:** gross contribution from brand fees and measured
  outcomes minus variable delivery cost, not gross merchandise value.
- **Catalogue freshness:** percentage of active products within the stated
  refresh policy and with valid price/URL/image fields.

### Phase KPI table

| KPI | POC target | Pilot target | Full deployment target |
|---|---:|---:|---:|
| Top-five recommendation relevance | ≥75% | ≥80% | ≥85% |
| Grounded product/price claims | ≥95% | ≥97% | ≥98% |
| Product or brand click-through | Instrument only | ≥15% | ≥20% |
| Activated-user 30-day repeat | Instrument only | ≥20% | ≥30% |
| Product URL validity | ≥95% | ≥97% | ≥98% |
| Catalogue within refresh policy | ≥85% | ≥90% | ≥95% |
| Critical privacy/security issues open | 0 | 0 | 0 |
| Reviewer enrichment failure recovery | Manual runbook tested | ≤2 business days | ≤1 business day |
| Median first useful response | Measure baseline | ≤8 seconds | ≤5 seconds |
| Monthly variable cost per active shopper | Baseline | ≤€4 | ≤€3 |
| Paying or renewing brands | 0–2 design partners | ≥30% of pilot brands | ≥50% of active brands |

Targets are decision thresholds, not performance guarantees. They should be
re-baselined after the first 100 labelled sessions and 10 brand interviews.

### Pilot → full deployment greenlight

Proceed only when all of the following are true for two consecutive monthly
measurement periods, unless the decision board documents an exception:

1. Top-five relevance is at least 80% and groundedness at least 97% on a fixed,
   versioned evaluation set.
2. No critical privacy/security issue remains open; AI disclosure, vendor
   agreements, transfer review, retention, and rights workflow are operational.
3. At least 30% of pilot brands renew, pay, or sign a documented continuation
   agreement, and at least five provide usable testimonials or case evidence.
4. Product/brand click-through is at least 15%, with a credible attribution
   method and no material increase in complaints.
5. Catalogue freshness is at least 90%, and reviewer workload is sustainable
   within the planned operating budget.
6. Monthly variable cost per active shopper is at or below €4, or an identified
   revenue stream covers the excess.
7. The base case shows a credible path toward approximately €2,750 monthly
   steady-state business value and month-19 break-even; update the ROI model
   with observed pilot data before approving scale.

### Stop, pause, or redesign conditions

Pause acquisition or enrichment if groundedness drops below 95%, stale prices or
broken links become material, reviewer queues exceed capacity for two weeks,
variable costs exceed the high case in the ROI assessment for two months, or a
privacy/vendor control is unresolved. Redesign the offer if brands value
visibility but will not pay or if shoppers click but do not return.

## 6. Commercialisation model

### Recommended model: managed B2B2C discovery

Olive should begin as a managed B2B2C service:

```text
Brands / collectives pay for verified discovery and reporting
                         |
                         v
        Olive maintains catalogue + AI shopper experience
                         |
                         v
       Shoppers discover products and click to brand channels
```

The model keeps checkout, fulfilment, returns, and payment liability with the
brand. Olive monetises the discovery layer through recurring brand fees and,
where technically and legally agreed, attributable referral fees. This avoids
the operational and regulatory complexity of becoming a marketplace too early.

### Revenue streams

1. **Recurring brand subscription:** predictable revenue for catalogue
   inclusion, freshness monitoring, and reporting.
2. **Managed enrichment fee:** higher tier for onboarding, refresh monitoring,
   corrections, and campaign support.
3. **Performance/referral fee:** only where clicks or outcomes can be measured
   and the commercial terms are transparent.
4. **Sponsored discovery:** defer until relevance safeguards, labelling, and
   non-manipulative ranking rules are documented; sponsored placement must not
   be presented as unbiased recommendation.

### Unit economics model

Track contribution by cohort rather than aggregate revenue:

```text
Monthly contribution per brand
= subscription + attributable referral contribution
  − catalogue/reviewer cost − variable infrastructure cost
```

The pilot should establish customer acquisition cost, payback period, brand
retention, support minutes per brand, variable model cost, enrichment cost, and
contribution margin. A brand is ready for renewal when its measured value is
clear enough to justify the fee without relying on unverified sales claims.

### Scale decision

Scale only the parts that are repeatable: onboarding, catalogue validation,
refresh scheduling, attribution, partner reporting, and support. Move from
local SQLite/in-process operations to managed durable infrastructure before
expanding materially, and complete a fresh privacy/security/compliance review
before adding persistent user profiles, payments, or high-impact personalisation.

## 7. Decision cadence and ownership

- **Weekly pilot review:** Product, engineering, operations, and partnerships
  review quality, cost, catalogue freshness, incidents, and feedback.
- **Monthly business review:** Sponsors review KPI trends, partner economics,
  cash envelope, and whether acquisition should increase, pause, or change.
- **Phase gate board:** Product lead, engineering lead, operations/privacy owner,
  and one commercial stakeholder sign the exit decision.
- **Quarterly strategy review:** Revisit geography, pricing, model/provider
  choices, compliance scope, and the scale thesis using observed evidence.

The next committed decision is the POC exit review at the end of week 4. No
full-deployment spend should be approved before the pilot gate is evidenced.
