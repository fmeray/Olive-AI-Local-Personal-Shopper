# Olive architecture

Olive is a website for discovering independent Berlin fashion brands and
products: a FastAPI public site with a streaming LangGraph chat, plus an
internal Streamlit admin for curating the brand database. It combines a local catalogue, optional
Gemini embeddings, local vector retrieval, optional Pinecone synchronization,
Firecrawl enrichment, SQLite persistence, and a checkpointed LangGraph agent.

## System overview

```text
   Browser ── HTTPS proxy ──> FastAPI website (olive/web)      Streamlit admin.py
                                 |                                   (internal only)
        +------------------------+---------------------+                    |
        |                        |                     |                    v
   POST /api/chat (SSE)   /brands, /brands/<slug>    /map           brand_profiles,
        |                 server-rendered pages      Leaflet        candidates, jobs
        v                        |                                          |
   ShopperAgent            Runtime (catalogue,  <───────── LocalDB / SQLite ┘
        |                  index, brands)
        v
   LangGraph StateGraph
             |
       +-----+-----------------------------+
       |                                   |
       v                                   v
   stylist node                    catalog_tools node
       |                                   |
       +---------- tools_condition <-------+
       |
       v
   MemorySaver checkpoint
       |
       v
   ChatGoogleGenerativeAI (GEMINI_MODEL, gemini-3.5-flash) + LangSmith tracing

       search_catalog -> LocalVectorStore -> grounded results
       submit_brand  -> SQLite candidate queue

       Embeddings -> LocalVectorStore cache
                         |
                         +-> Pinecone product/brand retrieval

MVP data paths:

CSV + olive_ingest.json -> geocode -> local catalogue -> warm vector cache
Pinecone brands -> Reviewer enrichment -> Firecrawl -> embeddings -> products
```

## End-to-end MVP process

### Startup

1. Streamlit loads settings and the approved CSV plus `data/olive_ingest.json`.
2. Postal codes are enriched with cached geocoding results.
3. The local vector store calls `load_or_build()`. Matching catalogue IDs reuse
   the warm NumPy cache; changed catalogues are embedded and saved.
4. Pinecone is connected when configured, but the full catalogue is not
   upserted during UI startup.
5. The LangGraph agent and its in-process `MemorySaver` are created as cached
   runtime resources.

### Customer request

1. Streamlit assigns the browser session a stable `thread_id` and accepts text
   and optional image attachments.
2. The latest user message enters the LangGraph `stylist` node.
3. The model autonomously responds or calls `search_catalog`.
4. Retrieval embeds the search text, searches Pinecone products first, and
   falls back to brands or the local vector store when needed.
5. The graph returns a grounded streamed response; tool payloads stay hidden
   from the customer.
6. Returned products update the lookbook. Existing results remain visible when
   Olive asks a clarification question.

### Product enrichment

Product discovery is deliberately outside the customer request path. A
reviewer starts `olive.enrich_products` from the admin app or CLI. The
job reads brand URLs from Pinecone, skips brands scraped within 14 days, calls
Firecrawl once per eligible brand, embeds normalized products, upserts
deterministic product IDs, and updates the parent brand metadata.

## Main components

### `olive/web/` (public website)

`app.py` builds the FastAPI app. `runtime.py` loads, once at startup, the
profile-aware catalogue, the local vector index, Pinecone and the shared
`ShopperAgent`, and derives the brand directory, slugs, facets, similar brands
(nearest neighbours in the loaded index, no API call) and map points.

Pages are server-rendered Jinja templates (`templates/`), so brand pages are
indexable and fast; JavaScript is used only for the chat (`static/js/chat.js`)
and the map (`static/js/map.js`, Leaflet bundled locally).

`POST /api/chat` accepts a multipart message plus up to 4 photos and streams
server-sent events: `token` (answer text), `results` (recommendation cards),
`done` (message id for feedback) or `error` (a generic message; details are
logged). A random, HttpOnly session cookie maps each browser to one LangGraph
`thread_id`, so the conversation continues across messages and reloads; the
browser keeps a text-only copy in `sessionStorage` to redraw it. The agent keeps
search results per `thread_id`, so concurrent visitors never see each other's
results.

Hardening: strict Content-Security-Policy (`'self'` scripts and styles, no
inline code), `X-Frame-Options`, `nosniff`, HSTS and `Secure` cookies in
production, GZip, input limits (2,000 characters, 4 photos, PNG/JPEG/WebP,
`MAX_UPLOAD_MB`), a 20-messages-per-minute limit per client IP, and the model's
text is rendered through a small escaping Markdown renderer (no raw HTML, no
model-supplied images). Photos are sent to the model and never stored: chat
logs hold the text with a `[n image(s) omitted]` marker.

### `admin.py` (internal admin)

Password-gated Streamlit app with three tabs: **Brand profiles** (edit,
approve, reject, publish), **Brand submissions** (customer suggestions) and
**Operations** (product enrichment). It is bound to localhost in
`compose.yaml` and is not meant to be exposed publicly.

### `olive/config.py`

`Settings` loads `.env` using Pydantic Settings. It centralizes:

- the Gemini API key and model for the chat agent;
- the Gemini embedding model (`GEMINI_EMBEDDING_MODEL`);
- Pinecone index, region, namespace, and dimension;
- Firecrawl, Tavily, and reviewer credentials;
- `APP_ENV`, upload limits, and chat-log retention.

In `APP_ENV=production` the default `change-me` reviewer password is
refused (reviewer tools stay locked) and internal error details are hidden from
users. Passwords are compared in constant time.
- local CSV, SQLite, and vector-index paths;
- LangSmith/LangChain tracing variables.

`configure_langsmith()` exports the tracing settings for the LangSmith SDK. Both `LANGCHAIN_*`
and `LANGSMITH_*` variable names are supported. EU tracing uses the API
endpoint:

```text
https://eu.api.smith.langchain.com
```

The `eu.smith.langchain.com` address is the dashboard URL, not the SDK API
endpoint.

### `olive/agent.py`

`ShopperAgent` is a LangGraph `StateGraph` using `MessagesState` and a
`MemorySaver` checkpointer. The model autonomously decides whether to respond,
ask a clarification, search, submit a brand, or continue after a tool call.
Python does not implement slot filling or scripted questions.

The graph is:

```text
START -> stylist -> tools_condition -> END
                    |
                    +-> catalog_tools -> stylist
```

The `stylist` node invokes `ChatGoogleGenerativeAI(model=GEMINI_MODEL)` (default
`gemini-3.5-flash`, a low-cost tier that reliably follows the persona) with the persona
and grounding policy. The separate `catalog_tools` node is a `ToolNode` that
exposes `search_catalog` and `submit_brand`. The modular role boundary makes it
possible to add curator or concierge roles without replacing the persistence
and UI contract.

`answer_stream()` uses LangGraph message streaming so tool messages are not
shown to the customer. `thread_id`, run names, tags, and role metadata are
passed in the graph config. When LangSmith tracing is enabled, LangGraph nodes
and model/tool runs are traced under the configured project.

For retrieval, `search_catalog` embeds the request once and queries Pinecone
product vectors first. It applies optional city and maximum-price metadata
filters. If no product vectors match, it queries brand vectors. If Pinecone is
unavailable, the same product-first/brand-fallback policy runs against the
local vector store. Normal chat never performs live Firecrawl scraping.

### `olive/catalog.py` and `olive/models.py`

`load_catalog()` reads the CSV into `CatalogItem` records. It also reads
`data/olive_ingest.json` when available and appends extracted products to the
brand records.

Important fields include:

- `doc_type`: `brand` or `product`;
- brand, city, website, categories, and description;
- product name, price, currency-derived EUR price, product URL, and image URL;
- latitude and longitude for future location features.

### `olive/enrich_products.py`

This is the idempotent product-refresh path. It lists and fetches Pinecone
vectors, selects `doc_type="brand"` records with valid URLs whose
`scraped_at` is older than 14 days, then performs one rate-limited Firecrawl
structured scrape per eligible brand. Products are normalized, embedded with
Gemini `gemini-embedding-2` (1536-dim), and upserted with deterministic IDs. Successful
runs update the parent brand's `scraped_at` and `product_count` metadata.

It can run from the CLI or the admin app's **Operations** tab:

```bash
python3 -m olive.enrich_products
python3 -m olive.enrich_products --force
```

The admin action is explicit; enrichment is not
run during normal app startup or customer chat.


## Brand profiles

`olive/profiles.py` defines `BrandProfile`, the curated record Olive
recommends from. Product types, gender and price tier use controlled
vocabularies so they can be filtered reliably; style tags, materials and
sustainability are free text. Profiles live in the `brand_profiles` SQLite table
with a status of `draft`, `approved` or `rejected`.

```text
CSV brand -> Firecrawl homepage markdown -> Gemini structured output -> draft
draft -> reviewer edits / approves / rejects -> Publish -> local index + Pinecone
```

`catalog.apply_profiles()` merges profiles into the catalogue at load time:
rejected brands (and their products) are removed; brands whose own site shows
they don't sell fashion are removed unless approved. `catalog.embedding_text()`
is the single definition of the embedded text, used by the local index,
ingestion, product enrichment and `olive.reembed`; the local cache is keyed by a
fingerprint of that text, so profile edits trigger a rebuild.

Retrieval prefers products. When no product matches, it falls back to brands,
filtered by the profile: a garment request ("coat") maps to product types
(`coats`), `gender` keeps matching and unisex brands, and `max_price` compares
with the brand's lowest known price. Brands without a profile are not returned
for garment requests, since their product range is unknown. The source CSV's
revenue range is no longer shown as a price.

## Ingestion and RAG

### Batch ingestion

Run:

```bash
python3 -m olive.ingest
```

The batch pipeline performs:

1. Load the configured CSV.
2. Geocode brand postal codes with `pgeocode.Nominatim`.
3. Extract products from each brand website with Firecrawl.
4. Normalize product URLs and image URLs.
5. Create separate brand and product text representations.
6. Embed them with Gemini (`GEMINI_EMBEDDING_MODEL`) when a key is set.
7. Upsert brand and product records to Pinecone when configured.
8. Write a portable local export to `data/olive_ingest.json`.

Product embeddings are separate from brand embeddings. This allows retrieval
to return specific pieces with prices and shop links rather than only brand
profiles.

### Local retrieval

`LocalVectorStore` creates a NumPy matrix for the loaded catalogue. At runtime,
The website runtime loads the CSV plus `olive_ingest.json`, then calls
`load_or_build()`. The cache stores both vectors and catalogue IDs; unchanged
catalogues reuse `data/olive_vectors.npz` without another bulk embedding call.
When IDs change, the matrix is rebuilt and the cache is replaced. Queries are
embedded and ranked with a cosine-like dot product. City, price, and document
type filters are applied during ranking.

If no Gemini key is set, a deterministic local hash embedding is used so the
application can still start for demos. Its semantic quality is lower than the
Gemini embedding path.

### Pinecone

`PineconeStore` creates the configured index if it does not exist and can
synchronize catalogue vectors and metadata through the ingestion workflow.
Pinecone is the preferred runtime retrieval store when configured. The active
`search_catalog` implementation queries product vectors first and brand vectors
only as a fallback. The Streamlit app does not upsert the full catalogue during
UI startup, which keeps first render responsive. The local vector store remains
the offline fallback.

## Firecrawl data and caching

Firecrawl is used only by offline/operator jobs, never during page render:

### Product extraction

Product extraction runs through `olive/ingest.py`. Its results are persisted
to `data/olive_ingest.json`, then loaded into the local catalogue and embedded
on the next app startup.

### Lookbook media

The lookbook renders direct catalogue/product media only. It never scrapes
websites while rendering, so a slow brand website cannot block the chat.

## Persistence

`olive/db.py` owns the local SQLite fallback. The database contains:

- `candidates`: customer/discovery brand submissions and reviewer status;
- `chat_logs`: one row per turn (text only), tool names, model, language;
  rows older than `CHAT_LOG_RETENTION_DAYS` (default 90) are purged at startup;
- `recommendation_feedback`: thumbs-up/thumbs-down feedback keyed by thread.

SQLite runs in WAL mode with a busy timeout so concurrent sessions can write
safely.

The default database is `data/olive.sqlite3`. The database is created and
migrated through `CREATE TABLE IF NOT EXISTS` statements when `LocalDB` starts.

Generated local artifacts are ignored by Git:

- `data/olive.sqlite3`;
- `data/olive_vectors.npz`;
- `data/olive_ingest.json`.

The app reuses `olive_vectors.npz` when its stored catalogue IDs *and*
embedding model match the current configuration; the file is written
atomically. It is safe to delete, although it will be regenerated on
the next startup.

## Reviewer workflow

The reviewer workflow lives in `admin.py`.

```text
customer/user suggestion
        |
        v
SQLite candidates(status="new")
        |
        +-- reviewer approves -> approved
        |
        +-- reviewer rejects  -> rejected
```

The page is protected by `REVIEWER_PASSWORD`. The current reviewer workflow
updates candidate status and notes. Product enrichment is an explicit
operational action available from the admin app's Operations tab or the
`olive.enrich_products` CLI; approval itself does not block on Firecrawl or
embedding work.

## Observability

Tracing turns on automatically when a LangSmith API key is configured
(`LANGSMITH_API_KEY` or `LANGCHAIN_API_KEY`); an explicit
`LANGSMITH_TRACING=false` / `LANGCHAIN_TRACING_V2=false` turns it off. The
project defaults to `olive-mvp-eu` and the EU LangSmith API endpoint.

The LangGraph run, each Gemini call, and each tool call appear as runs.
Streamed Gemini runs carry token counts and LangSmith can price them; earlier streamed
`ChatOpenAI` runs had no usage data and therefore showed no cost.

## Deployment

### Local development

Docker is not required:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
uvicorn olive.web.app:app --reload   # website
streamlit run admin.py                # admin
```

### Docker

The `Dockerfile` builds one production image: non-root user,
`APP_ENV=production`, `/app/data` volume, and a health check on `/healthz`.
`compose.yaml` runs it twice: `web` (uvicorn, one worker, behind a TLS proxy)
and `admin` (Streamlit, bound to localhost), sharing `./data`.

```bash
docker compose up -d --build
```

For production, use a managed database and durable object storage instead of
relying on a container filesystem. Keep API keys in deployment secrets, serve the
website over HTTPS only, and review EU data-processing requirements for each
external provider.

## Known boundaries and next improvements

- Make ingestion incremental using website/product hashes.
- Download and version preview assets if remote screenshot URLs are unstable.
- Add durable production checkpoint storage instead of in-process `MemorySaver`.
- Extend the `tests/` suite to ingestion and end-to-end agent turns (with a
  stubbed model).
- Replace the shared reviewer password with real per-user authentication.
