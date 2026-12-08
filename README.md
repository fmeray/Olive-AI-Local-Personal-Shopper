# Olive — Local Personal Shopper

Olive is a bilingual Streamlit personal shopper for German fashion and
accessory brands. It provides:

- a Google Gemini (`gemini-3.5-flash`) shopping agent;
- grounded catalogue retrieval using Gemini `gemini-embedding-2` embeddings (1536-dim);
- deterministic local-vector fallback so the app runs without external services;
- bilingual grounded shopper chat with strict catalogue context through a
  LangGraph `StateGraph`;
- checkpointed multi-role agent flow (`stylist` and `catalog_tools`) using
  `MemorySaver`, with LangSmith tracing when configured;
- batch Firecrawl product extraction persisted to `data/olive_ingest.json`;
- outfit/inspiration image analysis through the vision-capable chat model;
- structured recommendation cards with non-blocking catalogue media;
- conversational personal-shopper behavior with a warm opening greeting;
- brand suggestion intake and password-protected reviewer queue;
- local SQLite storage for chat logs (text only, with retention), feedback,
  and brand candidates.

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the design; compliance notes are in
[`compliance/`](compliance/).

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
# create .env with the variables listed under Configuration below
streamlit run app.py
```

`GEMINI_API_KEY` is required; it powers both the chat agent and the embeddings. Pinecone, Tavily, Firecrawl
and LangSmith are optional; without Pinecone, retrieval uses the local vector
index built from `data/FashionBrandsBerlin-RevenueBase.csv` (not tracked in
Git — place it in `data/` or set `DATASET_PATH`).

Run the tests:

```bash
pytest
```

Attach an outfit photo from the native `+` button in the chat input. The modern
Streamlit attachment flow supports image uploads and, on compatible devices,
camera capture. Olive can also accept multiple images in one message.

Open the reviewer page from Streamlit's multipage navigation. Set
`REVIEWER_PASSWORD`; with `APP_ENV=production` the default `change-me` is
refused and reviewer tools stay locked.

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
using only facts on the site. Review them in the reviewer page under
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

The same job is available from the authenticated **Reviewer drawer** in the
main app. It writes deterministic `prod::<brand>::<hash>` vector IDs, so
re-running it updates existing products instead of creating duplicates.

Lookbook cards render direct catalogue media only; websites are never scraped
while the page renders, so a slow brand site cannot block chat.

## Docker (production)

The image runs as a non-root user with `APP_ENV=production`, stores state in
the `/app/data` volume, and reports health at `/_stcore/health`.

```bash
docker build -t olive-mvp .
docker run --env-file .env -p 8501:8501 olive-mvp
```

Mount the data directory so the dataset is available and the SQLite database
and vector cache survive container restarts:

```bash
docker run --env-file .env \
  -v "$PWD/data:/app/data" \
  -p 8501:8501 olive-mvp
```

The app loads and indexes the dataset on first startup. If the CSV changes,
restart the container; the local vector index is rebuilt during startup.
Pinecone synchronization is handled by the ingestion workflow rather than
blocking the Streamlit UI startup. Use `PINECONE_DIMENSION=1536`, matching the
Gemini embeddings (requested at 1536 dimensions).

If Pinecone is not visible after startup, rebuild/restart the container so the
current code and `.env` are loaded, then check the sidebar's `Pinecone:` status.
The configured cloud and region must match the Pinecone serverless region.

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
app.py                     Streamlit chat + lookbook
pages/1_Reviewer_Admin.py  reviewer queue
olive/                     config, catalogue, embeddings, retrieval, agent, persistence, jobs
tests/                     pytest suite
compliance/                GDPR / EU AI Act notes
```
