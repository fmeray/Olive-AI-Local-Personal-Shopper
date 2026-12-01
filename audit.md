# Olive MVP Audit

## Purpose

This file records the product and implementation decisions made during the
Olive build conversation. It is an architecture/process audit, not a copy of
the source code.

## Decisions

### Product scope

- Olive is a bilingual local-fashion personal shopper focused on independent
  German clothing and accessory brands.
- The n8n workflow is treated as a small proof of concept, not the MVP
  architecture.
- The MVP is a Python/Streamlit application based on the technical
  specification.
- The MVP must support grounded recommendations, optional image analysis,
  catalogue maps, agent inspection, brand suggestions, and reviewer approval.

### Data source and Docker

- The seed catalogue is the local CSV at
  `data/FashionBrandsBerlin-RevenueBase.csv`.
- The MVP must not download the catalogue from GitHub or use `DATASET_URL`.
- The Docker image copies the CSV into `/app/data/` during `docker build`.
- The app indexes the bundled catalogue during startup.
- To use a new bundled dataset, replace the local CSV before building the
  image and rebuild it.
- A runtime bind mount may replace the image copy for development, but this is
  optional and remains local filesystem input.

### Search and web providers

- OpenAI is used for chat, embeddings, and optional vision analysis.
- `text-embedding-3-small` is the requested embedding model with 1,536
  dimensions.
- Tavily is the discovery/search provider.
- Firecrawl is the scraping/evidence provider for candidate brand pages.
- Firecrawl is also an agent tool for live product and collection requests; its
  scraped content is embedded and added to the active RAG index before the
  final response.
- Exa is explicitly not used and has been removed from the MVP configuration,
  dependencies, and discovery code.
- Scraped web content is evidence for review and must not be treated as an
  approved recommendation until reviewed.

### Storage and retrieval

- Local SQLite stores candidates and text-only chat logs for the MVP.
- Local NumPy vectors provide a no-credentials fallback, allowing the app to
  run without Pinecone or OpenAI credentials.
- Pinecone has an adapter for the hosted retrieval path, but the current app
  defaults to local retrieval.
- Supabase is deferred until production persistence and EU infrastructure are
  provisioned.

### Privacy and safety

- Uploaded shopper images are processed in memory and are not stored in the
  local database or chat logs.
- The shopper agent may recommend only catalogue records retrieved from the
  approved local index.
- The reviewer queue is required before discovered or submitted brands become
  approved catalogue content.
- The default reviewer password must be changed before deployment.
- API keys belong in `.env`; they must not be committed or embedded in
  workflow/source files.

## Current architecture

```text
Streamlit UI
  ├─ bilingual chat + image upload
  ├─ recommendation cards
  ├─ Pydeck Germany map
  ├─ conversational agent
  └─ brand suggestion form
          │
          ▼
Shopper agent
  ├─ clarification guardrail
  ├─ optional OpenAI vision description
  ├─ local/Pinecone catalogue retrieval
  └─ grounded OpenAI response
          │
          ├─ local SQLite candidates/chat logs
          └─ reviewer page

Discovery process
  Tavily search → candidate URLs → Firecrawl evidence scrape → human review

Agent live retrieval
  shopper query → local RAG → agent decides live lookup → Firecrawl scrape
  → embed scraped content → add to RAG → retrieve enriched context → response

Container
  Docker image → Streamlit app + bundled CSV + runtime dependencies
```

## Important files

- `app.py`: main Streamlit application.
- `olive/config.py`: environment and runtime configuration.
- `olive/catalog.py`: CSV loading and query filter extraction.
- `olive/embeddings.py`: OpenAI embeddings with local hash-vector fallback.
- `olive/vector_store.py`: local vector retrieval.
- `olive/pinecone_store.py`: optional Pinecone adapter.
- `olive/agent.py`: grounded shopper behavior and clarification guardrails.
- `olive/vision.py`: in-memory image analysis.
- `olive/discovery.py`: Tavily discovery plus Firecrawl scraping.
- `olive/db.py`: SQLite candidates and chat logs.
- `olive/geocode.py`: postal-code enrichment and city fallback coordinates.
- `olive/etl.py`: local catalogue index rebuild entry point.
- `pages/1_Reviewer_Admin.py`: reviewer approval queue.
- `Dockerfile`: image build containing the catalogue.
- `.env.example`: configuration template.
- `n8n/`: previous PoC; not the MVP runtime.

## How to run

### Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

The app can run with no API keys using local embeddings and the checked-in
CSV. Add `OPENAI_API_KEY` for hosted chat, multilingual embeddings, and image
analysis. Add `TAVILY_API_KEY` and `FIRECRAWL_API_KEY` for discovery and web
evidence scraping.

### Docker

```bash
docker build -t olive-mvp .
docker run --env-file .env -p 8501:8501 olive-mvp
```

The dataset must exist in the repository before `docker build`. The app is
available at `http://localhost:8501`.

For development-only dataset replacement:

```bash
docker run --env-file .env \
  -v "$PWD/data:/app/data" \
  -p 8501:8501 olive-mvp
```

### Rebuild the local index

```bash
python3 -m olive.etl
```

The Streamlit app also rebuilds the local index at startup. Rebuild after
changing the catalogue or embedding configuration.

## Process decisions

1. Read the full technical specification before implementation.
2. Identify the existing n8n workflow as the PoC.
3. Build the MVP in new Python modules without replacing the PoC.
4. Start with local fallbacks so missing cloud credentials do not block the
   first run.
5. Add provider integrations behind configuration flags.
6. Keep recommendations grounded in approved catalogue records.
7. Put the seed dataset inside Docker rather than downloading it remotely.
8. Validate with Python compilation and repository diff checks.

## Known gaps and required fixes

The following items are intentionally not complete production features yet:

- Pinecone is not the default runtime store; local vectors are used by default.
- Supabase persistence is not wired into the main runtime.
- Product-level catalogues are not yet extracted from brand shops.
- Firecrawl live RAG enrichment is implemented, but full onboarding criteria
  scoring and automatic structured profile extraction still need to be added.
- Monthly product ETL, vision enrichment, and scheduled jobs are not complete.
- Tavily/Firecrawl candidate discovery is still a helper path and is not yet
  exposed as a dedicated admin trigger.
- Reviewer approval currently changes candidate status but does not trigger a
  complete scrape-and-upsert pipeline.
- Authentication, HTTPS, rate limiting, audit retention, and production
  session management still need hardening.
- EU data residency must be verified and configured for each provider before
  production use.
- The default `REVIEWER_PASSWORD=change-me` is unsafe for deployment.
- The current Docker image build should be validated in the target deployment
  environment; host-level Docker validation was limited by the development
  environment.

## Definition of MVP readiness

The MVP is ready for an internal demo when:

- the Docker image builds successfully;
- the bundled CSV loads without any network dependency;
- a text request returns only catalogue-grounded recommendations;
- an image request produces a style description without persisting the image;
- the map renders approved catalogue locations;
- a brand suggestion appears in the reviewer queue;
- reviewer approval and rejection work;
- all required API keys and provider regions are documented;
- the default reviewer password has been replaced.

