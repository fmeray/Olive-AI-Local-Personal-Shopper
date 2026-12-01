# Olive — Local Personal Shopper MVP

Olive is a bilingual Streamlit personal shopper for German fashion and
accessory brands. This MVP implements the core of the technical specification:

- grounded catalogue retrieval using `text-embedding-3-small` when OpenAI is configured;
- deterministic local-vector fallback so the app runs without external services;
- bilingual grounded shopper chat with strict catalogue context;
- agent-triggered Firecrawl enrichment that feeds scraped evidence back into RAG;
- optional outfit/inspiration image analysis through the OpenAI vision-capable model;
- structured recommendation cards and a Pydeck Germany map;
- conversational personal-shopper behavior with a warm opening greeting;
- brand suggestion intake and password-protected reviewer queue;
- Docker deployment and local SQLite persistence for the MVP.

The original n8n workflow remains in [`n8n/Workflow.json`](n8n/Workflow.json) as
the earlier proof of concept.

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

Open the reviewer page from Streamlit's multipage navigation. Its default
password is `change-me`; set `REVIEWER_PASSWORD` before deployment.

## Docker

```bash
docker build -t olive-mvp .
docker run --env-file .env -p 8501:8501 olive-mvp
```

The dataset is copied into the image by the `Dockerfile`, so it must be present
before `docker build`. Alternatively, mount a replacement CSV and set
`DATASET_PATH` to its container path:

```bash
docker run --env-file .env \
  -v "$PWD/data:/app/data" \
  -p 8501:8501 olive-mvp
```

The app loads and indexes the dataset on first startup. If the CSV changes,
restart the container; the local vector index is rebuilt during startup. When
`PINECONE_API_KEY` is configured, startup also creates `PINECONE_INDEX_NAME`
if missing and upserts the catalogue embeddings into it. Use
`PINECONE_DIMENSION=1536`, matching `text-embedding-3-small`. When a shopper
asks for live products, prices, availability, or a current collection, the
agent invokes Firecrawl, embeds the scraped page content, adds it to the
active RAG index, and retrieves the enriched context before answering.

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
used to discover candidate brand URLs and Firecrawl scrapes their pages for
review evidence. The current MVP
uses local SQLite and local vectors by default; Pinecone has an adapter, while
Supabase and the full scheduled ETL remain the next production-hardening step.

## Data and privacy

The CSV is the initial approved-catalogue seed. User photos are processed in
memory and are not written to SQLite or chat logs. The app stores text-only
chat logs locally for the MVP. Before production use, configure EU data
residency for all providers, confirm dataset licensing, add authentication and
HTTPS, and replace the default reviewer password.

See [`olive/`](olive/) for configuration, retrieval, agent, vision, geocoding,
and persistence modules.
