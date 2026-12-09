# Olive — Local Personal Shopper

Olive is a bilingual personal shopper for independent Berlin fashion labels:
a public website (FastAPI) with a streaming chat, a brand directory, brand pages
and a map, plus an internal admin app (Streamlit) for curating the brand
database. It provides:

- a Google Gemini (`gemini-3.5-flash`) shopping agent;
- grounded catalogue retrieval using Gemini `gemini-embedding-2` embeddings (1536-dim);
- deterministic local-vector fallback so the app runs without external services;
- bilingual grounded shopper chat with strict catalogue context through a
  LangGraph `StateGraph`;
- checkpointed multi-role agent flow (`stylist` and `catalog_tools`) using
  `MemorySaver`, with LangSmith tracing when configured;
- batch Firecrawl product extraction persisted to `data/olive_ingest.json`;
- outfit/inspiration image analysis through the vision-capable chat model;
- a website: chat with a live "edit" of recommendation cards, a filterable
  brand directory, a page per brand (indexable by search engines) and a map;
- a password-protected admin app for brand profiles, submissions and jobs;
- local SQLite storage for chat logs (text only, with retention), feedback,
  and brand candidates.

Compliance notes (GDPR, EU AI Act) are in [`compliance/`](compliance/).

## Screenshots

**Personal shopper:** describe what you want, or share an outfit photo, and Olive
streams an answer while your picks fill the edit on the right.

![Olive personal shopper chat](docs/screenshots/personal-shopper.png)

**Brand directory:** independent labels filtered by product, style, who they
design for and price, built from curated brand profiles.

![Olive brand directory](docs/screenshots/brand-directory.png)

**Map:** brands across Berlin by postcode area; solid pins are stores, hollow pins
registered addresses.

![Olive brand map](docs/screenshots/brand-map.png)

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
scripts/fetch_vendor.sh                      # map library (git-ignored)
cp .env.example .env                         # then fill in GEMINI_API_KEY
uvicorn olive.web.app:app --reload          # website  → http://localhost:8000
streamlit run admin.py                       # admin    → http://localhost:8501
```

`GEMINI_API_KEY` is required; it powers both the chat agent and the embeddings. Pinecone, Tavily, Firecrawl
and LangSmith are optional; without Pinecone, retrieval uses the local vector
index built from `data/FashionBrandsBerlin-RevenueBase.csv` (not tracked in
Git — place it in `data/` or set `DATASET_PATH`).

Run the tests:

```bash
pytest
```

The website pages are `/` (chat), `/brands` (directory with filters),
`/brands/<slug>` (brand page) and `/map`. Shoppers can attach up to 4 outfit
photos (PNG/JPEG/WebP, `MAX_UPLOAD_MB` each) with the camera button; photos are
sent to the model and never stored.

The admin app needs `REVIEWER_PASSWORD`; with `APP_ENV=production` the default
`change-me` is refused and the admin stays locked.

## Brand database

Olive recommends from curated **brand profiles**: for each brand, the product
types it sells, who it is for, style tags, price tier and range, materials,
sustainability claims, Berlin store address, and a shopper-facing summary.

```bash
python3 -m olive.profiles --limit 5   # draft a few profiles to check quality
python3 -m olive.profiles             # draft profiles for all brands without one
python3 -m olive.profiles --publish   # push current profiles to the index + Pinecone
```

Drafts are written by Gemini (`GEMINI_EXTRACTION_MODEL`, default
`gemini-3.5-flash-lite`) from each brand's website, scraped with Firecrawl,
using only facts on the site. Review them in the admin app under
**Brand profiles**: edit, approve or reject, then press **Publish to search**.
Drafts are used until reviewed; rejected brands, and brands whose website
shows they don't sell fashion (unless approved), are left out.

## Ingestion

Run the batch ingestion job after changing the source catalogue or when fresh
product data is needed:

```bash
python3 -m olive.ingest               # scrape products + embed everything
python3 -m olive.ingest --local-only  # re-embed brands from the CSV only
```

After changing `GEMINI_EMBEDDING_MODEL`, re-embed what is already stored in
Pinecone in place (same IDs and metadata, no re-scraping):

```bash
python3 -m olive.reembed
```

On the Gemini free tier, embeddings are limited to 100 per minute; the jobs
wait automatically when the limit is hit.

The job geocodes brands, extracts products with Firecrawl, embeds brands and
products, upserts them to Pinecone when configured, and writes the portable
local product export to `data/olive_ingest.json`.

To enrich products directly from brand vectors already stored in Pinecone,
run the idempotent 14-day refresh job:

```bash
python3 -m olive.enrich_products
python3 -m olive.enrich_products --force
```

The same job is available in the admin app's **Operations** tab. It writes deterministic `prod::<brand>::<hash>` vector IDs, so
re-running it updates existing products instead of creating duplicates.

Lookbook cards render direct catalogue media only; websites are never scraped
while the page renders, so a slow brand site cannot block chat.

## Deployment (Docker)

```bash
docker compose up -d --build
```

[`compose.yaml`](compose.yaml) runs two services from one image, sharing
`./data` (CSV, SQLite database, vector cache):

- **web**: the public website on port 8000 (uvicorn, health check at
  `/healthz`). Put a TLS-terminating reverse proxy (Caddy, nginx or a cloud load
  balancer) in front of it; uvicorn trusts its `X-Forwarded-*` headers.
- **admin**: the Streamlit admin, bound to `127.0.0.1:8501` only. Reach it over
  an SSH tunnel or VPN; it is not meant to be public.

The image runs as a non-root user with `APP_ENV=production`, which turns on
HSTS and `Secure` cookies (so serve it over HTTPS) and locks the admin until a
real `REVIEWER_PASSWORD` is set. The website runs **one worker** on purpose:
conversation memory and the chat rate limit (20 messages/minute per IP) live in
process memory. Scaling to several instances needs a shared store for both
(e.g. a LangGraph Postgres checkpointer and Redis).

On startup the website loads the catalogue and reuses the vector cache if the
catalogue text and embedding model are unchanged; otherwise it re-embeds
(a few minutes on the Gemini free tier). Use `PINECONE_DIMENSION=1536`.

## Configuration

Required:

```text
GEMINI_API_KEY
GEMINI_MODEL=gemini-3.5-flash
GEMINI_EXTRACTION_MODEL=gemini-3.5-flash-lite   # brand-profile drafting
GEMINI_EMBEDDING_MODEL=gemini-embedding-2
REVIEWER_PASSWORD
```

Runtime settings: `APP_ENV` (`development`/`production`), `LOG_LEVEL`,
`MAX_UPLOAD_MB` (default 10), `CHAT_LOG_RETENTION_DAYS` (default 90).

Optional integrations: Pinecone (`PINECONE_*`), Tavily (`TAVILY_API_KEY`),
Firecrawl (`FIRECRAWL_API_KEY`), and LangSmith (`LANGSMITH_*`). Tavily is
used to discover candidate brand URLs and Firecrawl scrapes products and review
evidence. LangSmith tracing turns on automatically when `LANGSMITH_API_KEY` (or
`LANGCHAIN_API_KEY`) is set; set `LANGSMITH_TRACING=false` to disable it.
Gemini runs report token usage while streaming, so LangSmith shows cost per run. For EU tracing, use the API endpoint
`https://eu.api.smith.langchain.com` (the `eu.smith.langchain.com` URL is the
dashboard, not the SDK endpoint).

## Data and privacy

The CSV is the initial approved-catalogue seed. User photos are processed in
memory only; chat logs store the text of each turn with an
`[n image(s) omitted]` marker, and are purged after `CHAT_LOG_RETENTION_DAYS`.
Before going live, configure EU data residency for all providers, confirm
dataset licensing, and serve the app behind HTTPS.

## Project layout

```text
olive/web/                 public website: FastAPI app, templates, static files
admin.py                   internal admin (Streamlit): profiles, submissions, jobs
olive/                     config, catalogue, profiles, embeddings, retrieval, agent, persistence, jobs
tests/                     pytest suite (website tests use a fake agent; no API keys)
compose.yaml, Dockerfile   deployment
compliance/                GDPR / EU AI Act notes
```
