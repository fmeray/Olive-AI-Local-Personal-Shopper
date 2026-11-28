# Olive: Local Brands Personal Shopper (Germany, hosted in the EU)

*Status: draft v10, 2026-11-27. Added: EU hosting and data residency, LangSmith evals, prompt caching, confirmed Cohere fallback, Tavily as primary search API and Exa as secondary discovery source, and OpenAI `text-embedding-3-small` for embeddings. Still lean: no emails, no MCP, no FastAPI, no registration UI (see backlog, section 13).*

## 1. Overview

**Olive** is a sassy AI personal shopper in a chat. It helps people in **Germany** discover **local clothing and accessory brands** ("local" = based in Germany). Shoppers chat in German or English, send a photo of something they like, and get brand recommendations from a curated index of **human-approved** brands. The app and its data are **hosted in the EU**.

Brands get into the index through the chat itself:

1. **Customers suggest** a brand (name or URL).

2. **Brands introduce themselves** in the chat by answering a few questions (country, URL, contact, category).

3. **A discovery agent finds** candidates on the web and in the news (Tavily, Exa).

All three go to one **review queue**; a human approves before anything is listed.

## 2. Problem

Shoppers who want to buy local struggle to find local brands. Discovery depends on Instagram, influencers, word of mouth or chance. There is no single place to find them, and small brands depend on social algorithms to be found.

## 3. Why AI is necessary (the core argument)

Without AI this is a directory with filters. AI is required for:

1. **The personal-shopper conversation:** understanding style, occasion and budget in free text, asking follow-ups, explaining why a brand fits.

2. **Semantic search across languages:** a German query must find a brand described in English, and the other way round.

3. **Turning a URL into a profile:** an agent reads a brand's website and drafts the profile, categories and translation, so reviewing takes seconds instead of minutes.

4. **Finding brands:** no list of local brands exists; an agent searches, extracts brand mentions, removes duplicates and judges them against our criteria.

5. **Understanding photos:** a vision model turns a photo into a searchable description.

**Proof of need:** LangSmith experiments comparing keyword search vs Olive, plus onboarding and photo tests (section 9).

## 4. MVP scope

**In**

* Olive Chat (Streamlit): German and English, text and **photo upload**

* Search over approved brands (RAG on Pinecone using OpenAI `text-embedding-3-small`)

* One intake path in the chat for customer suggestions and brand self-introductions

* Onboarding agent: URL -> draft profile (translation, tags, product-style description)

* Review queue page for the reviewer (approve / reject / edit)

* Lean discovery agent (Tavily first; Exa secondary for web/find-similar if time allows), run on demand

* LangSmith tracing and evals

* Prompt caching (prompt structure) and Cohere fallback for the chat model

* Seed of about 30-50 Germany brands

**Out for now (see backlog)**
Sending emails, MCP server, FastAPI backend, registration/claim/verification, accounts, Reddit, image embeddings, multiple countries, geocoding, payments, analytics, NewsAPI.

## 5. Stack

| Layer | Choice | Notes | 
| ----- | ----- | ----- | 
| App / hosting | **Streamlit** | Chat page + a password-protected reviewer page. Calls the Python code directly, so no separate backend is needed. Keep the logic in a small Python package (`olive/`). **Check the hosting region** (see 7); if it cannot be set to the EU, run the app in a container on an EU host. | 
| LLM (primary) | **OpenAI** | Chat model for the shopper, cheaper model for extraction/qualification, vision for photos. Use an **EU data-residency project** (7). Structured outputs for extraction. | 
| LLM (fallback) | **Cohere** (confirmed) | Fallback for the text chat model only (6.7). | 
| Vector DB | **Pinecone** | Approved brands only. Create the index in an EU region (1536 dimensions to match `text-embedding-3-small`). | 
| Embeddings | **OpenAI `text-embedding-3-small`** (confirmed) | Multilingual-capable (1536-dim default), routed via the EU OpenAI project. Validate German <-> English retrieval in LangSmith. One model only: vectors from different models cannot share an index. | 
| Database | One hosted DB in an EU region (e.g. Supabase/Postgres) | Candidates, brands, review decisions, chat logs. | 
| Orchestration | **LangGraph + LangChain** | Chat agent (tools) and the onboarding/discovery pipeline. | 
| Observability / evals | **LangSmith (EU region)** | Tracing, datasets, evaluators, experiments (9). | 
| Discovery sources | **Tavily** (primary), **Exa** (secondary: web/news, find-similar) | See 6.3. | 
| n8n | Optional | Only if you want to showcase it, for example to trigger a weekly discovery run. | 
| ML | Embedding models | Classifier on review decisions only if time allows. | 

## 6. Architecture

### 6.1 Olive Chat

Persona: sassy, friendly personal shopper. Opening line along the lines of "Hi! Where are you at? Not stalking, but if you want to discover local brands, I'm your girl/guy." Voice details can wait.

Flow: Olive asks where the shopper is (city in Germany), what they are looking for (style, occasion, budget), then recommends.

Tools:

* `search_brands(query, city?, category?, price_range?)`: RAG over Pinecone. Everything is in Germany, so there is no country filter. City is a preference: if the city has no brands, Olive says so and shows Germany-wide or online-shop brands.

* `search_by_photo(photo)`: see 6.5.

* `submit_brand(name_or_url, country, city?, contact?, category?, note, submitted_by)`: single intake tool. `submitted_by` is `customer` or `brand`. Creates a candidate in the review queue.

Behaviour rules:

* Replies in the shopper's language (German or English).

* **Only recommends brands in the approved index. Never invents a brand.** If nothing matches, says so and offers to pass the idea to the reviewer.

* Brand mode: if someone says they are a brand, Olive asks a few fixed questions (country, URL, contact, category), then calls `submit_brand`. It tells them the reviewer will check the information. Contacting the brand is manual and out of scope for now.

* Treats web content and user-provided URLs as untrusted data (prompt injection, unsafe URLs).

* Session memory only (no accounts).

### 6.2 Pinecone: what goes in

* **Only approved brands.** Candidates, rejected and removed brands stay in the database, not in the index.

* One text index (1536 dimensions for `text-embedding-3-small`, cosine similarity). Metadata: brand_id, city, region, categories, price_range, language.

* The text embedded per brand is the profile: description (German original + English), categories, **product/style description** (see 6.5), city.

* On removal, delete the brand's vectors.

### 6.3 Sourcing and review

```
Customer suggestion | brand intake in chat | discovery agent (Tavily, Exa)
   -> Resolve to a brand website (needed for news articles/blogs)
   -> Dedupe (domain + fuzzy name)
   -> Onboarding agent: fetch the site -> check criteria -> draft profile (DE/EN) -> describe 3-5 product images
   -> Review queue (Streamlit page): Approve / Reject / Edit
   -> On approve: embed (text-embedding-3-small) -> Pinecone -> listed


```

* **The onboarding agent (URL -> profile) is the core AI piece** and is shared by all three inputs.

* **Discovery sources as adapters.** Each source returns the same fields (url, title, snippet, date, source type), so adding one is small.

  * **Tavily (primary):** AI-optimized web search API. Use it for targeted discovery queries per city and category (e.g., `"unabhängiges Modelabel Hamburg"`, `"fair fashion brands Berlin"`), returning clean, LLM-ready snippets and URLs directly. Great free/starter tier for MVP runs.

  * **Exa (secondary, optional):** neural web search and **find-similar** engine. Use it to expand discovery from your approved seed list (give it the URL of an approved brand and get similar brand sites back) or for niche semantic queries if Tavily yield needs supplementing. Exa is pay-as-you-go; check current pricing and free credits.

* Store only the **URL and a short evidence note** from each source, not the article text.

* Lean discovery agent: an LLM generates search queries per city/category, runs them via Tavily (and optionally Exa find-similar), extracts brand mentions, dedupes, and passes URLs to the onboarding agent. Triggered by a button or script. If time runs short, this is the first thing to cut.

* Social media is not scraped; handles found on websites can be stored as plain links.

* **Review decisions are logged** (approve/reject + reason) and can later tune the prompts.

### 6.4 Qualification criteria

A candidate must:

1. Be an **independent brand** (not a big retailer, marketplace or chain)

2. Sell **clothing or accessories**

3. Be **based in Germany** (imprint/legal address, "based in" statement, local shop or studio). Shipping to Germany is not enough. German sites must have an imprint, which makes this easy to check.

4. Be **active** (site live, products visible)

5. Have its **own website or shop link**

Each criterion: pass / fail / unknown, with evidence. "Unknown" goes to the reviewer.

### 6.5 Photo upload: how it works

Goal: the shopper sends a picture ("something like this") and Olive finds similar items from approved brands.

**Two sides, one text space (approach A):**

1. **When a brand is onboarded:** the agent picks 3-5 product images from the brand's site. A vision model writes a short style/product description (for example "relaxed linen shirts, earthy tones, small-batch"). Only the **text** is stored and embedded with the profile. No brand images are copied, which also avoids image-rights trouble.

2. **When a shopper uploads a photo:** a vision model describes the item in structured form: item type, colour, material, fit, style keywords. Olive may ask a follow-up ("what do you like about it?"). The description becomes the search query against Pinecone.

3. **Results:** top matches, with Olive explaining why.

4. **Privacy:** the uploaded photo is processed in memory and not stored; it is not sent to LangSmith traces (log the text description only). Olive describes garments only and does not identify people in photos.

5. **Limits:** matches brand style at brand level, not the exact product. Quality depends on the product descriptions.

Streamlit: recent versions let the chat input accept files; otherwise use a file uploader next to the chat.

**Later:** image embeddings (a fashion-tuned image model such as Marqo-FashionSigLIP, or Jina CLIP v2, which is multilingual) in a second index for true photo-to-photo matching, compared against approach A.

### 6.6 Prompt caching (cost and latency)

OpenAI prompt caching is automatic. A request benefits when it starts with an identical prefix of at least 1,024 tokens. Rules for Olive:

* **Order the prompt:** static content first (persona, rules, criteria, tool definitions, few-shot examples in German and English), dynamic content last (city, retrieved brands, the user's message).

* **Keep the static part byte-identical** between requests: no timestamps, session IDs or user data at the top; do not reorder tools.

* Make the static part long enough to qualify (persona + rules + tools + examples will usually exceed 1,024 tokens).

* Apply the same structure to the onboarding and qualification prompts (long fixed instructions, short variable input).

* **Measure it:** check the `cached_tokens` field in the usage data and view it in LangSmith traces. Also check current pricing: some newer models reportedly charge extra for cache writes, so caching pays off for prompts reused often (like the chat system prompt), not for one-off prompts.

### 6.7 Fallback strategy (Cohere — Confirmed)

* **Scope:** the text chat model only. If the OpenAI call fails or times out, retry once, then switch to a Cohere chat model (using LangChain's `.with_fallbacks([cohere_llm])` on the chat model).

* **Not for embeddings:** `text-embedding-3-small` (1536 dimensions) is locked in for the Pinecone index. A different embedding model produces vectors that do not fit the Pinecone index, and a second index would double the data and the work, so skip it.

* **Photos:** a fallback may not support vision. If the vision call fails, Olive says photo search is unavailable right now and continues in text.

* **Differences to expect:** tool-calling behaviour, tone (the sassy persona), and no shared prompt cache. Check the Cohere data-processing terms and region for user chat data before using it with real users.

* **Test it:** run the same LangSmith dataset against both models and compare quality; fall back only if the quality is acceptable.

* Build it last (see build order).

## 7. Europe: hosting and data

Assumption: "Europe" means the app and its data are hosted in the EU (GDPR-friendly); the launch market stays Germany. Checklist (verify each before launch):

* **OpenAI:** data residency is set per project; create a new project with Europe as the region and call the EU endpoint (`eu.api.openai.com`) for both chat/vision models and `text-embedding-3-small`. It cannot be changed on existing projects, and some features are not covered.

* **LangSmith:** use the EU region (`eu.smith.langchain.com`; set the SDK endpoint to the EU API URL). EU is available on all plans at the same price. A data-processing agreement can be requested via support.

* **Pinecone:** choose an EU region when creating the index.

* **Database:** choose an EU region (for example Frankfurt).

* **Streamlit app:** check where it is hosted; otherwise use a container on an EU host.

* **Third parties outside the EU** (Tavily, Exa, Cohere): send them no personal data. Search queries are brand queries; do not forward user chat text. Cohere as a chat fallback would receive user text: check its terms/DPA first.

* Chat logs and traces can contain personal data (city, preferences). Keep them minimal, set a retention period, do not store photos, and add a short privacy notice.

* This is not legal advice; check requirements before going public (imprint and privacy policy are needed for a public site).

## 8. Data model (lean)

* **Brand:** id, name, slug, website, country (Germany), city, categories

  , price_range, description_de, description_en, product_style_description, contact (as given, for the reviewer only), source (seed / tavily / exa / customer / brand), status (approved / removed), created_at

* **Candidate:** id, name, website, city, category, contact, source, submitted_by (customer / brand / discovery), evidence

   (url + short note), criteria_scores, draft_profile, status (new / approved / rejected / duplicate), reviewer_notes, created_at

* **ReviewDecision:** id, candidate_id, decision, reason, edits, timestamp

* **ChatLog:** session_id, language, messages (text only), tool calls, recommended brand_ids, model used (primary / fallback)

## 9. Evaluation with LangSmith

Set up tracing from the start (EU region). Datasets and evaluators:

* **Search dataset:** 20 realistic queries (10 German, 10 English, some cross-lingual) testing `text-embedding-3-small` retrieval. Experiment 1: keyword baseline vs Olive. Metrics: precision@5, cross-lingual hit rate.

* **Chat evaluators:**

  * **No invented brands (code evaluator):** extract the brand names/IDs in Olive's answer and check that every one exists in the approved index. Target: 0 invented.

  * **Language match:** reply is in the user's language.

  * **Relevance / tone (LLM judge):** does the answer fit the request and the persona; spot-check manually.

  * **Honest "no match":** queries with no good answer should not produce a forced recommendation.

* **Photo dataset:** 15 test photos, human-judged top-3 relevance.

* **Onboarding agent:** field accuracy of drafted profiles vs manual, and time to review one candidate.

* **Discovery agent:** % of candidates approved per source (Tavily vs Exa vs find-similar), brands found per run, cost per approved brand.

* **Reliability and cost:** cached-token share, latency, cost per chat, and primary vs fallback model quality (OpenAI vs Cohere) on the same dataset.

* Present results in one before/after table plus a LangSmith experiment screenshot.

## 10. Build order (time-boxed, cut from the bottom)

1. **Core:** EU project setup (OpenAI, Pinecone 1536-dim index, DB, LangSmith) + seed about 30-50 Germany brands (use the onboarding agent to draft profiles from URLs and embed with `text-embedding-3-small`) + chat with text search + cache-friendly prompt structure + LangSmith tracing.

2. **Review queue and intake:** `submit_brand` in the chat for customers and brands, reviewer page.

3. **Photo upload** (approach A).

4. **Evaluation** in LangSmith (datasets, evaluators, keyword baseline) and polish. Do this before the next steps so you always have results to show.

5. **Lean discovery agent** with Tavily as primary search API.

6. **Cohere fallback** for the chat model (small).

7. **Exa** as a secondary discovery source (neural search + find-similar), only if there is time.

Cut line: if time is short, stop after step 4 or 5. Steps 6 and 7 are the first to go.

## 11. Risks

* **Time/scope:** mitigated by the build order and cut line.

* **Chat inventing brands:** strict grounding in the approved index, tested with a code evaluator.

* **Thin data:** with 30-50 brands, many queries return "no match". Seed varied brands across a few cities and categories.

* **Wrong "based in Germany" calls:** imprint/legal address as evidence, reviewer checks.

* **Listing brands without their consent:** only public business information, labelled as not yet confirmed by the brand. Offer a way to ask for removal (a contact address) and check legal requirements before going public.

* **Prompt injection / unsafe URLs** from websites, search results and user links: treat as data, restrict tools, validate URLs.

* **Photo search quality:** only as good as the product descriptions.

* **Search API limits:** Tavily free tier monthly credit cap and Exa pay-as-you-go costs; cap queries per discovery run.

* **Fallback quality and data protection:** Cohere may behave differently on tool calls/tone and is an external data processor requiring DPA/region checks.

* **Cost:** vision calls, search APIs and caching behaviour; cap images per brand and queries per run.

* **Streamlit:** reruns on each interaction (use `st.session_state`); hosting region to check.

## 12. Open decisions

* Confirm: "Europe" = EU hosting and data residency (not a wider market than Germany)

* Confirm: the fallback provider is Cohere -> **Confirmed: Cohere**

* Text embedding model (test German/English) -> **Confirmed: OpenAI `text-embedding-3-small`**

* Which database (EU region) and where Streamlit is hosted

* OpenAI chat/vision model choices and budget

* Which cities to seed first (Berlin, Hamburg, Munich, others)

* Whether to show n8n (weekly discovery trigger) or skip it

* Final deadline, to fix the cut line

## 13. Backlog (v2 / future go-to-market)

* **Olive MCP server:** let people use Olive's directory from their own AI assistant (distribution and B2B angle)

* **Brand outreach by email:** confirm / edit / refuse links, reminder, suppression list (needs legal review, especially in Germany)

* **Brand registration, claim flow and verification badge**

* **FastAPI backend** (needed once there are registration forms, an MCP server or other clients)

* **Image embeddings** for photo-to-photo search

* Reddit as a discovery source; social signals

* Accounts and cross-session memory

* More countries and languages; city-level distance search (for example with OpenRouteService)

* Paid tiers, affiliate links, brand analytics

* Sustainability verification

* Additional news/press discovery APIs for production use