# Olive architecture

Olive is a Streamlit application for discovering independent German fashion
brands and products. The current MVP combines a local catalogue, optional
OpenAI embeddings, local vector retrieval, optional Pinecone synchronization,
Firecrawl enrichment, SQLite persistence, and a checkpointed LangGraph chat UI.

## System overview

```text
                         +----------------------+
                         |       Streamlit       |
                         |       app.py          |
                         +----------+-----------+
                                    |
             +----------------------+----------------------+
             |                      |                      |
             v                      v                      v
       Chat + images          Lookbook cards       Reviewer page
             |                      |                      |
             v                      v                      v
       ShopperAgent       Direct media only       LocalDB / SQLite
             |               in card render
             v                      |
       LangGraph StateGraph         +--> detail dialog -> snapshot cache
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
   ChatOpenAI gpt-4o-mini + LangSmith node tracing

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
reviewer starts `olive.enrich_products` from the Reviewer drawer or CLI. The
job reads brand URLs from Pinecone, skips brands scraped within 14 days, calls
Firecrawl once per eligible brand, embeds normalized products, upserts
deterministic product IDs, and updates the parent brand metadata.

## Main components

### `app.py`

The Streamlit entry point. It is responsible for:

- page configuration and two-column layout;
- initializing cached runtime resources;
- restoring conversation and lookbook state from `st.session_state`;
- rendering chat history, image attachments, product cards, and website links;
- handling the native `st.chat_input(accept_file="multiple")` attachment flow;
- displaying product details and recently viewed pieces;
- logging chat turns and recommendation feedback to SQLite.

The lookbook is stored in `st.session_state.last_results`. A new turn only
replaces it when the agent returns catalog results, so a clarification question
does not make the previous lookbook disappear. Each browser session receives a
stable LangGraph `thread_id`; the graph checkpoint, rather than the UI list,
owns the conversation history.

The `+` attachment control supports image uploads and, depending on the
browser/device, camera capture. Uploaded images are converted to data URLs for
the OpenAI request and are displayed in the user chat bubble. They are not
written to SQLite or the filesystem.

### `olive/config.py`

`Settings` loads `.env` using Pydantic Settings. It centralizes:

- OpenAI credentials and EU-compatible base URL;
- Pinecone index, region, namespace, and dimension;
- Firecrawl, Tavily, Cohere, and reviewer credentials;
- local CSV, SQLite, and vector-index paths;
- LangSmith/LangChain tracing variables.

`create_openai_client()` creates the OpenAI client and wraps it with
`langsmith.wrappers.wrap_openai` when tracing is enabled. Both `LANGCHAIN_*`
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

The `stylist` node invokes `ChatOpenAI(model="gpt-4o-mini")` with the persona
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
`text-embedding-3-small`, and upserted with deterministic IDs. Successful
runs update the parent brand's `scraped_at` and `product_count` metadata.

It can run from the CLI or the password-gated Reviewer drawer:

```bash
python3 -m olive.enrich_products
python3 -m olive.enrich_products --force
```

The same operation is available behind the password-gated **Reviewer drawer**
in `app.py`. The drawer is an explicit operational action; enrichment is not
run during normal app startup or customer chat.

### Round 1 n8n PoC

The earlier workflow is preserved under `Round1_PoC_n8n/`. It is a separate
proof-of-concept ingestion and chat path and is not imported by the MVP.
Import [`Round1_PoC_n8n/n8n/Workflow.json`](Round1_PoC_n8n/n8n/Workflow.json)
into n8n, create the OpenAI, Pinecone, and Tavily credentials, and use
[`Round1_PoC_n8n/.env.example`](Round1_PoC_n8n/.env.example) as the environment
template for self-hosted n8n. The PoC uses the same `mvp-olive` index but has
its own workflow memory and agent behavior.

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
6. Embed them with `text-embedding-3-small` when OpenAI is available.
7. Upsert brand and product records to Pinecone when configured.
8. Write a portable local export to `data/olive_ingest.json`.

Product embeddings are separate from brand embeddings. This allows retrieval
to return specific pieces with prices and shop links rather than only brand
profiles.

### Local retrieval

`LocalVectorStore` creates a NumPy matrix for the loaded catalogue. At runtime,
`app.py` loads the CSV plus `olive_ingest.json`, then calls
`load_or_build()`. The cache stores both vectors and catalogue IDs; unchanged
catalogues reuse `data/olive_vectors.npz` without another bulk embedding call.
When IDs change, the matrix is rebuilt and the cache is replaced. Queries are
embedded and ranked with a cosine-like dot product. City, price, and document
type filters are applied during ranking.

If OpenAI is unavailable, a deterministic local hash embedding is used so the
application can still start for demos. Its semantic quality is lower than the
OpenAI embedding path.

### Pinecone

`PineconeStore` creates the configured index if it does not exist and can
synchronize catalogue vectors and metadata through the ingestion workflow.
Pinecone is the preferred runtime retrieval store when configured. The active
`search_catalog` implementation queries product vectors first and brand vectors
only as a fallback. The Streamlit app does not upsert the full catalogue during
UI startup, which keeps first render responsive. The local vector store remains
the offline fallback.

## Firecrawl data and caching

There are two separate Firecrawl use cases:

### Product extraction

Product extraction runs through `olive/ingest.py`. Its results are persisted
to `data/olive_ingest.json`, then loaded into the local catalogue and embedded
on the next app startup.

### Brand website previews

The lookbook renders direct catalogue/product media only. It does not scrape
websites while cards are being built, so a slow brand website cannot block the
chat or shadow the lookbook during a Streamlit rerun. If a card has no direct
image, the UI shows a lightweight placeholder.

`get_brand_snapshot()` is called lazily only when the user opens the product
detail dialog. The function tries Firecrawl screenshot/branding data first and
falls back to website OG-image metadata.

Preview data is not embedded as normal RAG text. Instead it is persisted in the
`brand_snapshots` SQLite table:

```text
website -> snapshot JSON -> fetched_at
```

Snapshots are considered fresh for 30 days. Streamlit adds a one-hour
in-process cache above SQLite. This means an app restart does not cause a new
Firecrawl request for every previously seen brand.

The cache contains presentation metadata such as screenshot URL, logo URL,
OG-image URL, and extracted colors. It does not store uploaded customer
photos.

## Persistence

`olive/db.py` owns the local SQLite fallback. The database contains:

- `candidates`: customer/discovery brand submissions and reviewer status;
- `chat_logs`: serialized conversation turns and tool names;
- `recommendation_feedback`: thumbs-up/thumbs-down feedback;
- `brand_snapshots`: persistent Firecrawl/OG preview cache.

The default database is `data/olive.sqlite3`. The database is created and
migrated through `CREATE TABLE IF NOT EXISTS` statements when `LocalDB` starts.

Generated local artifacts are ignored by Git:

- `data/olive.sqlite3`;
- `data/olive_vectors.npz`;
- `data/olive_ingest.json`.

The app reuses `olive_vectors.npz` when its stored catalogue IDs match the
current catalogue. It is safe to delete, although it will be regenerated on
the next startup.

## Reviewer workflow

The multipage reviewer page is `pages/1_Reviewer_Admin.py`.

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
operational action available from the main app's Reviewer drawer or the
`olive.enrich_products` CLI; approval itself does not block on Firecrawl or
embedding work.

## Observability

When tracing is enabled, OpenAI chat and embedding calls use the LangSmith
wrapper. The project defaults to `olive-mvp-eu` and the EU LangSmith API
endpoint. Tracing requires a valid LangSmith API key and one of:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=olive-mvp-eu
LANGCHAIN_ENDPOINT=https://eu.api.smith.langchain.com
```

or the equivalent `LANGSMITH_*` variables.

If the wrapper package is missing, the app falls back to an ordinary OpenAI
client so the chat remains usable, but no LangSmith traces are emitted. Install
the full `requirements.txt` before diagnosing tracing.

## Deployment

### Local development

Docker is not required:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

### Docker

The repository includes a basic `Dockerfile` for reproducible deployment:

```bash
docker build -t olive-mvp .
docker run --env-file .env -p 8501:8501 olive-mvp
```

Mount `data/` when SQLite history, the ingestion export, or local artifacts
need to survive container replacement:

```bash
docker run --env-file .env \
  -v "$PWD/data:/app/data" \
  -p 8501:8501 olive-mvp
```

For production, use a managed database and durable object storage instead of
relying on a container filesystem. Keep API keys in deployment secrets, enable
HTTPS and authentication, and review EU data-processing requirements for each
external provider.

## Known boundaries and next improvements

- Make ingestion incremental using website/product hashes.
- Download and version preview assets if remote screenshot URLs are unstable.
- Add durable production checkpoint storage instead of in-process `MemorySaver`.
- Add automated tests for ingestion, tool grounding, cache expiry, and image
  attachment handling.
