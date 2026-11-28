# Olive Opportunities and Risks

**Prepared:** 28 November 2026  
**Scope:** Germany-only clothing and accessory discovery MVP  
**Sources:** [Olive.md](./Olive.md) and [sector_research.md](./sector_research.md)

## 1. Executive decision

Olive has a credible MVP opportunity if it is positioned as a **curated, Germany-specific fashion discovery assistant**, not as a general marketplace or guaranteed sustainability directory.

The opportunity is strongest in a focused launch:

- Berlin, Hamburg and Munich first;
- casual and occasion-oriented womenswear and menswear, plus accessories;
- text search and bilingual discovery before photo search;
- human-approved brands with explicit no-invention and no-match behaviour;
- public brand evidence and website hand-off rather than checkout.

The largest overall risks are inventory density, recommendation quality, origin qualification, privacy and brand-trust issues. These are tightly coupled, so the MVP should prioritize a strong proof in one city/category wedge before expanding.

## 2. Opportunities

| Priority | Opportunity | Why it matters | MVP use | Validation |
| --- | --- | --- | --- | --- |
| P0 | Grounded conversational discovery | General search and marketplaces are poor at understanding style, occasion and budget expressed naturally | Ask follow-ups, explain matches and never recommend outside the approved index | LangSmith relevance, no-invention and no-match evaluators |
| P0 | German-English semantic retrieval | Brands and shoppers may use different languages | Embed bilingual brand profiles and test cross-lingual retrieval | 20-query DE/EN dataset; precision@5 and cross-lingual hit rate |
| P0 | Curated local-brand inventory | Local discovery is fragmented across social media, word of mouth and large marketplaces | Start with 30-50 varied Germany brands | Coverage by city, category and price range |
| P0 | Human-reviewed qualification | AI extraction and web search can misclassify origin or independence | Use pass/fail/unknown evidence for every criterion and require reviewer approval | Reviewer agreement and wrong-origin incident rate |
| P1 | Brand onboarding at URL speed | Manual brand profiles can take too long | Turn a website into a bilingual draft profile for rapid review | Field accuracy and minutes per candidate |
| P1 | Continuous self-expanding inventory | Customer suggestions, brand submissions and discovery create three supply sources | One candidate queue and one review workflow | Approved candidates per source and cost per approved brand |
| P1 | City-level personalisation | A shopper may prefer local shops and nearby brands | Store city/region metadata and fall back to Germany-wide or online options | Search relevance by city and empty-result rate |
| P1 | Photo-assisted style discovery | Many shoppers begin with an image rather than a product term | Convert shopper photos to structured text and search brand-level style descriptions | 15-photo dataset and human top-3 relevance |
| P1 | Explainable trust | Curated and evidence-based answers can outperform open-web hallucinations | Cite why a brand fits style, city or category without inventing claims | User comprehension and trust testing |
| P2 | SEO and brand-content distribution | City/style queries can attract incremental discovery demand | Create pages only after inventory is sufficiently dense | Organic visits to approved shop links |
| P2 | Brand and customer referral flywheel | Brands and customers can submit candidates | Add low-friction intake from the chat | Submission volume and approval yield |
| P2 | Future brand analytics | Repeated approved listings may reveal referral demand | Add only with an opt-in and transparent model | Qualified conversions and brand interest |

## 3. Strategic strengths

### 3.1 Narrow category definition

Olive excludes chains, marketplaces, non-German brands and global fulfilment. This makes qualification and the approved index easier to defend, but it also makes inventory breadth a hard constraint.

### 3.2 Cumulative proprietary ground truth

The valuable asset is not merely a Pinecone index. It is the growing record of:

- reviewed brand profiles;
- German- and English-language descriptions;
- city and category metadata;
- approval and rejection decisions;
- evidence for origin and independence;
- search quality by language and intent.

This data can improve onboarding and recommendations over time while keeping the review boundary explicit.

### 3.3 Discovery plus advice in one workflow

Olive can ask what a shopper wants, translate intent into a search query, match approved inventory and explain the result. This is more useful for an underspecified request than a static directory.

### 3.4 EU-trust positioning

EU-hosted infrastructure and text-only trace design can differentiate Olive in a market where AI chat, search and photo data face high user and regulatory scrutiny.

## 4. Critical risks

| Severity | Risk | Failure mode | Prevention and mitigation | Trigger to stop or revise |
| --- | --- | --- | --- | --- |
| Critical | Thin approved inventory | Olive gives repetitive, weak or forced recommendations | Target city/category coverage, make no-match honest, expand supply before promotion | Repeated queries fail precision@5 or have unacceptable no-match rates |
| Critical | Hallucinated brands | Olive recommends something not in its approved index | Retrieve only approved IDs, verify names/IDs in generated answers and return zero invented brands as a target | Any inventoried-brand failure |
| Critical | Wrong Germany or independence decision | Olive promotes retailers, chains or non-German brands | Require evidence and human review for pass/fail/unknown criteria | Disagreement or complaints reveal a systematic qualification error |
| Critical | GDPR/DPA failure | Chat, photo or trace data is transferred or retained contrary to commitments | EU projects and regions, text-only logs, no photo storage, retention policy and third-party DPA checks | Any provider or region cannot meet the approved data-residence requirements |
| High | Weak retrieval quality | Cross-lingual and fashion-style searches miss good brands | Run DE/EN keyword baselines and Pinecone experiments; improve profile text and metadata | Precision@5 or cross-lingual hit rate misses agreed MVP thresholds |
| High | Photo search disappointment | Results are style-level matches rather than exact items | Present it explicitly as brand style matching, improve 3-5 product descriptions and test 15 photos | Top-3 human relevance remains weak |
| High | Prompt or unsafe-URL injection | Website or search content influences tools or policies | Treat web content as untrusted, validate domains/URLs and restrict tools | Any unexpected external data action or tool call |
| High | Listing-brand objections | Brands did not consent or information is inaccurate | Mark unconfirmed entries, use public business data, provide removal contact and seek legal review | A credible complaint or repeated inaccurate claims |
| High | Marketplace-expectation mismatch | Users expect checkout, stock or fulfilment Olive does not provide | Clearly describe discovery scope and hand off to brand shops | Low website-conversion or repeated "buy here" confusion |
| Medium | Vision and LLM cost growth | Discovery and image analysis exceed the MVP budget | Cap images per brand, cache static prompts and set query budgets | Cost per chat or approved brand exceeds the project budget |
| Medium | Search API limits or cost | Tavily or Exa discovery consumes credits quickly | Cap queries, store evidence URLs/notes and measure approval yield | Candidate approval yield is too low for cost |
| Medium | Fallback quality regression | Cohere changes tone or tool behaviour | Test on the same LangSmith dataset and restrict fallback to text chat | Fallback fails quality or privacy thresholds |
| Medium | Sustainability greenwashing | Olive implies a certification or impact claim Olive cannot verify | Publish neutral profiles and avoid sustainability scores or badges | Unsupported claims appear in profiles or answers |
| Medium | Streamlit operational risk | Reruns or hosting cause session or state problems | Use `st.session_state`, external database state and an EU host | Session loss or region verification fails |
| Low | Feature creep | MVP slips into accounts, MCP, checkout or image embeddings | Keep backlog items out and enforce the cut line | Timeline or core-quality validation slips |

## 5. Opportunity-risk interactions

### 5.1 Inventory is the main feedback loop

Discovery and intake can create supply, but supply quality depends on the review queue. Expanding quickly may add duplicate or weak candidates and raise human workload. The better initial loop is:

```text
Target city/category gaps
  -> run controlled discovery
  -> qualify and deduplicate
  -> review only likely candidates
  -> embed approved profiles
  -> measure search gaps
```

### 5.2 Curation is an asset and a constraint

Manual approval prevents hallucination and bad origin calls, but it also limits speed. Review decisions, edits and reasons should be stored to refine prompts and improve evidence extraction. The MVP should not attempt autonomous approval.

### 5.3 Photo search can raise more risk than value

Photo search may create a memorable demo, but exact matching is out of scope and privacy expectations are higher. It should follow text search, with a strict no-storage/no-LangSmith-photo rule.

### 5.4 EU hosting can block the fastest tools

Some provider regions, fallback models or endpoints may not satisfy the EU data-residence plan. The MVP must verify each provider before using real user content. If a fallback cannot meet the standard, disable it rather than silently route personal text outside the EU.

## 6. Prioritised opportunity plan

### Phase 1: prove value

1. Deploy EU-hosted core services and database.
2. Seed a balanced Berlin/Hamburg/Munich inventory.
3. Build text chat and bilingual semantic search.
4. Ground all answers in approved brand IDs.
5. Add the review queue and manual intake.
6. Run LangSmith datasets before adding more features.

**Exit criteria:**

- No invented approved-brand IDs.
- Acceptable precision@5 and cross-lingual retrieval.
- Honest no-match behaviour.
- Reviewer qualification evidence is reliable.
- Core infrastructure is confirmed EU-hosted.

### Phase 2: increase usability and supply

1. Add photo description search.
2. Add targeted Tavily discovery.
3. Improve city/category/price metadata.
4. Begin limited brand/customer supply loops.

**Exit criteria:**

- Photo top-3 relevance passes the user test.
- Discovery cost per approved brand is understood.
- A selected city/category wedge has usable inventory depth.
- Website hand-off is clear and functioning.

### Phase 3: optional expansion

Add Cohere fallback and Exa only if time and legal review allow. Defer MCP, FastAPI, registration, image embeddings, social scraping, accounts and payments.

## 7. Features to defer

The following should not determine MVP success:

- affiliate and sponsored ranking;
- payments or fulfilment;
- sustainability verification;
- brand claiming and verified badges;
- outbound email;
- accounts and cross-session memory;
- MCP server;
- Reddit discovery;
- image-vector search;
- additional countries;
- advanced geocoding.

They can create later defensibility, but they add risk and do not prove the central discovery proposition.

## 8. Go/no-go checkpoints

### Go to a limited public launch when

- the approved inventory is dense enough in at least one city/category wedge;
- zero-invention evaluation passes in normal and adversarial test sets;
- German/English retrieval is validated against a keyword baseline;
- origin and independence decisions have a stable reviewer process;
- privacy and EU-hosting requirements are verified;
- brand removal and review-objection processes exist.

### Pause or remain in pilot when

- no-match rates are high across realistic queries;
- cross-lingual retrieval underperforms the baseline;
- reviewer evidence is inconsistent;
- costs per approved brand or chat are not understood;
- external providers cannot meet data-residence or DPA requirements.

### Stop expansion when

- recommendations become unreliable as inventory grows;
- the review queue cannot keep up;
- users consistently expect checkout or inventory not offered;
- photo or third-party data handling conflicts with Olive's privacy commitments.
