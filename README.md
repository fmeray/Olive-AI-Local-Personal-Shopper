# Olive AI Local Personal Shopper

Olive is an AI personal shopper for clothing and accessory brands in Germany. It combines a curated local brand catalogue with semantic search and live web discovery:

- **Pinecone** stores and retrieves approved brand profiles.
- **OpenAI** provides the chat model and `text-embedding-3-small` embeddings.
- **Tavily** provides current web results when the local catalogue is not enough.
- **n8n** contains the working ingestion and chat workflow.
- **Streamlit, LangChain, LangGraph, and LangSmith** are dependencies for the planned Python application and evaluation workflow.

## Setup

1. Create a virtual environment and install dependencies:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` and fill in the OpenAI, Pinecone, and Tavily keys:

   ```bash
   cp .env.example .env
   ```

   `.env` is local-only and must not be committed. The n8n workflow uses its own credentials for these services; configure those credentials in n8n rather than placing keys in `n8n/Workflow.json`.

## Pinecone configuration

The current n8n workflow expects this index configuration:

| Setting | Value |
|---|---|
| Index | `olive-brands-eu-n8n` |
| Vector type | `dense` |
| Dimension | `1536` |
| Metric | `cosine` |
| Cloud | `aws` |
| Region | `us-east-1` |

The dimension must match `text-embedding-3-small`. If the embedding model changes, create or migrate to a compatible index before ingesting data.

## Run the n8n workflow

Import [`n8n/Workflow.json`](n8n/Workflow.json) into n8n and configure credentials for OpenAI, Pinecone, and Tavily. Then:

1. Create the Pinecone index once using the `Create Index` node, or create it manually with the settings above.
2. Run `Manual Trigger (Run Once to Load CSV)` to ingest [`data/FashionBrandsBerlin-RevenueBase.csv`](data/FashionBrandsBerlin-RevenueBase.csv).
3. Open the n8n chat interface and try: `I need a sustainable Berlin outfit under €150 for a summer wedding.`

Olive asks for missing city, style, occasion, or budget details, searches Pinecone first, and uses Tavily only for a weak local match or a current-collection request. Recommendations must be supported by tool results and can be returned in German or English.

See [`n8n/Workflow_documentation.md`](n8n/Workflow_documentation.md) for node details, privacy notes, troubleshooting, and maintenance guidance.

## Environment variables

`.env.example` lists the required and optional configuration. The minimum working setup is:

```text
OPENAI_API_KEY
PINECONE_API_KEY
TAVILY_API_KEY
```

LangSmith variables enable tracing/evaluation when `LANGCHAIN_TRACING_V2=true`. Exa and Cohere are optional and are not required by the current n8n workflow.

## Data and privacy

Shopper prompts are sent to the configured OpenAI model, web queries are sent to Tavily, and approved brand data is stored in Pinecone. Do not send personal data in discovery queries. Review provider retention and data-residency settings before using real customer information.
