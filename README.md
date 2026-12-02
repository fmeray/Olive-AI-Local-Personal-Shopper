# Olive — Local Personal Shopper MVP

Olive is a bilingual Streamlit personal shopper for German fashion and
accessory brands. This MVP implements the core of the technical specification:

- grounded catalogue retrieval using `text-embedding-3-small` when OpenAI is configured;
- deterministic local-vector fallback so the app runs without external services;
- bilingual grounded shopper chat with strict catalogue context through a
  LangGraph `StateGraph`;
- checkpointed multi-role agent flow (`stylist` and `catalog_tools`) using
  `MemorySaver`, with LangSmith tracing when configured;
- batch Firecrawl product extraction persisted to `data/olive_ingest.json`;
- outfit/inspiration image analysis through the OpenAI vision-capable model;
- structured recommendation cards with non-blocking catalogue media;
- conversational personal-shopper behavior with a warm opening greeting;
- brand suggestion intake and password-protected reviewer queue;
- persistent local SQLite storage for chat, feedback, candidates, and brand previews.

The original n8n workflow remains in [`Round1_PoC_n8n/n8n/Workflow.json`](Round1_PoC_n8n/n8n/Workflow.json)
as the earlier proof of concept. Its configuration template is
[`Round1_PoC_n8n/.env.example`](Round1_PoC_n8n/.env.example).

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

The app can run with no API keys using the checked-in CSV and a deterministic
local hash-vector index. For production-quality chat, multilingual embeddings,
and image analysis, set `OPENAI_API_KEY` in `.env`.

Attach an outfit photo from the native `+` button in the chat input. The modern
Streamlit attachment flow supports image uploads and, on compatible devices,
camera capture. Olive can also accept multiple images in one message.

Open the reviewer page from Streamlit's multipage navigation. Its default
password is `change-me`; set `REVIEWER_PASSWORD` before deployment.

## Ingestion

Run the batch ingestion job after changing the source catalogue or when fresh
product data is needed:

```bash
python3 -m olive.ingest
```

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

Brand website screenshots, logos, and OG images are not stored as vector
documents. Lookbook cards render direct catalogue media only, so website
scraping cannot block chat rendering. When a user opens a product detail
dialog, Olive may fetch a missing brand preview and cache it in the
`brand_snapshots` table in `data/olive.sqlite3` for 30 days. Streamlit's
one-hour cache provides a fast in-process layer while keeping presentation
assets separate from text RAG.

## Docker (optional)

Docker is not required for local development; the virtual-environment setup
above is enough. Use Docker for reproducible deployment or when sharing the
application with another environment.

```bash
docker build -t olive-mvp .
docker run --env-file .env -p 8501:8501 olive-mvp
```

The dataset is copied into the image by the current `Dockerfile`, so it must be
present before `docker build`. Alternatively, mount the data directory:

```bash
docker run --env-file .env \
  -v "$PWD/data:/app/data" \
  -p 8501:8501 olive-mvp
```

The app loads and indexes the dataset on first startup. If the CSV changes,
restart the container; the local vector index is rebuilt during startup.
Pinecone synchronization is handled by the ingestion workflow rather than
blocking the Streamlit UI startup. Use `PINECONE_DIMENSION=1536`, matching
`text-embedding-3-small`.

If Pinecone is not visible after startup, rebuild/restart the container so the
current code and `.env` are loaded, then check the sidebar's `Pinecone:` status.
The configured cloud and region must match the Pinecone serverless region.

## Configuration

Required for the hosted AI path:

```text
OPENAI_API_KEY
OPENAI_CHAT_MODEL=gpt-4o-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

Optional integration settings are listed in [`.env.example`](.env.example)
for Pinecone, Tavily, Firecrawl, Supabase, Cohere, and LangSmith. Tavily is
used to discover candidate brand URLs and Firecrawl scrapes products and review
evidence. LangSmith tracing is enabled with either the `LANGCHAIN_*` or
`LANGSMITH_*` variables. For EU tracing, use the API endpoint
`https://eu.api.smith.langchain.com` (the `eu.smith.langchain.com` URL is the
dashboard, not the SDK endpoint). The current MVP uses local SQLite and local
vectors by default; Pinecone has an adapter, while Supabase and scheduled ETL
remain optional production-hardening steps.

## Data and privacy

The CSV is the initial approved-catalogue seed. User photos are processed in
memory and are not written to SQLite or chat logs. The app stores chat logs,
candidate submissions, recommendation feedback, and cached brand preview
metadata locally for the MVP. Before production use, configure EU data
residency for all providers, confirm dataset licensing, add authentication and
HTTPS, and replace the default reviewer password.

See [`olive/`](olive/) for configuration, retrieval, agent, vision, geocoding,
and persistence modules.
