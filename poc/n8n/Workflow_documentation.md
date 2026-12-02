# Olive n8n Workflow Documentation

## 1. Purpose

This n8n workflow powers **Olive**, an AI personal shopper for clothing and accessory brands in Germany. It has two responsibilities:

1. Load the RevenueBase CSV into a Pinecone vector index.
2. Chat with a shopper, retrieve relevant local brands, and use Tavily for live web research when the local database is not sufficient.

The workflow definition is stored in [`Workflow.json`](./Workflow.json).

## 2. Architecture

```text
Data ingestion
HTTP Request (CSV) -> Extract from CSV -> Format RevenueBase Columns
                                      -> Pinecone Vector Store (Insert)
                                         ^       ^       ^
                                  Data Loader  Text Splitter  OpenAI Embeddings

Chat
When Chat Message Received -> Olive AI Agent -> response
                                  ^      ^      ^
                         Chat Model  Memory  Local DB Tool
                                                   ^
                                           Query Embeddings
                                  ^
                           Tavily Web Search Tool
```

The same Pinecone index, `mvp-olive`, is used for ingestion and retrieval.

## 3. Node reference

### Data ingestion nodes

| Node | Type | Function |
|---|---|---|
| Manual Trigger (Run Once to Load CSV) | Manual Trigger | Starts the ingestion run. |
| HTTP Request | HTTP Request | Downloads the RevenueBase CSV from the GitHub raw URL as a file. |
| Extract from CSV | Extract From File | Converts the downloaded CSV into one n8n item per brand. |
| Format RevenueBase Columns | Set | Creates `pageContent` plus metadata: `brand_name`, `city`, and `website`. |
| Default Data Loader | Document Default Data Loader | Turns `pageContent` into LangChain documents and attaches metadata. |
| Recursive Character Text Splitter | Text Splitter | Splits documents with a 100-character overlap. |
| OpenAI Embeddings (Ingest) | OpenAI Embeddings | Generates vectors for the documents. |
| Pinecone Vector Store (Insert) | Pinecone Vector Store | Inserts embedded documents into `mvp-olive`. |
| Create Index | HTTP Request | Creates the Pinecone index with 1,536 dimensions and cosine similarity. It is a one-time setup node. |

The generated document combines brand, city/country, website, categories, industry, description, employee range, and revenue range.

### Chat and agent nodes

| Node | Type | Function |
|---|---|---|
| When Chat Message Received | Chat Trigger | Receives the shopper’s message. |
| Olive AI Agent | AI Agent | Routes the request, calls tools, and writes the final answer. |
| OpenAI Chat Model | OpenAI Chat Model | Uses `gpt-4o-mini` with temperature `0.4`. |
| Window Buffer Memory | Window Buffer Memory | Keeps the last six conversation turns available to the agent. |
| Pinecone Vector Store Tool | Pinecone Vector Store | Exposes `search_local_brands`, returning up to five relevant matches. |
| OpenAI Embeddings (Query) | OpenAI Embeddings | Embeds the agent’s search query before the Pinecone lookup. |
| Tavily Web Search Tool | HTTP Request Tool | Calls Tavily `/search` with an AI-generated query and up to five results. |

## 4. Agent behavior

The agent system prompt defines this routing policy:

1. If city, style, occasion, or budget is missing, ask one or two concise clarifying questions before searching.
2. Once clear, search the local Pinecone database first with `search_local_brands`.
3. Use `tavily_web_search` only when the local database has no good match or the shopper asks for current or new collection information.
4. Never invent a brand; recommendations must be supported by tool results.
5. Respond in the shopper’s language, German or English.

## 5. Required configuration

For a self-hosted n8n setup, start from
[`../.env.example`](../.env.example). The workflow still requires matching
n8n credentials for OpenAI, Pinecone, and Tavily; environment variables do not
replace those credential objects. `REVENUEBASE_CSV_URL` is read by the HTTP
Request node and can override the default public CSV location.

Configure n8n credentials for OpenAI (chat and embeddings), Pinecone, and Tavily. The Pinecone index must use:

```text
Name:      mvp-olive
Vector:    dense
Dimension: 1536
Metric:    cosine
Cloud:     AWS
Region:    us-east-1
```

The 1,536 dimension must match the selected OpenAI embedding model. If that model changes, update the Pinecone index dimension accordingly.

## 6. First-time setup and operation

### Create the index

Run `Create Index` once, or create the index manually in Pinecone with the settings above. Do not repeatedly run it after the index exists; Pinecone will reject duplicate creation.

### Load the dataset

1. Confirm the CSV URL and credentials.
2. Confirm that the Pinecone index exists.
3. Run `Manual Trigger (Run Once to Load CSV)`.
4. Verify that extraction, formatting, and insertion complete successfully.
5. Check Pinecone index statistics for inserted vectors.

Run ingestion again when the source dataset changes. Repeated ingestion may add duplicate vectors; clear or replace the index first if a clean rebuild is required.

### Use Olive

Open the n8n chat interface and send a request such as: `I need a sustainable Berlin outfit under €150 for a summer wedding.` Olive asks for missing constraints, searches the local database, and may use Tavily when local results are insufficient.

## 7. Data and privacy notes

- Shopper prompts are sent to the configured OpenAI model.
- Live-discovery queries are sent to Tavily.
- Brand data is stored in the configured Pinecone index.
- Keep API keys in n8n credentials, never in expressions or JSON.
- Review data residency and retention settings before using real customer data.

## 8. Troubleshooting

| Symptom | Likely cause | Check |
|---|---|---|
| Index not found | Index was not created or names differ | Compare the index name in every Pinecone node. |
| Dimension mismatch | Embedding model and index dimensions differ | Confirm both are configured for 1,536 dimensions. |
| No local results | Ingestion or query embeddings failed | Inspect the ingestion execution and query embedding node. |
| Tavily fails | Missing credential or malformed request | Check the credential and generated `search_query`. |
| Empty CSV fields | Source headers changed | Compare headers with `Format RevenueBase Columns` expressions. |
| Duplicate recommendations | Dataset was ingested repeatedly | Rebuild or clean the Pinecone index. |

## 9. Maintenance checklist

- Keep `Workflow.json` and this document synchronized after node or connection changes.
- Re-test ingestion after CSV header changes.
- Test local retrieval and Tavily fallback after changing the agent prompt.
- Test German and English prompts, vague requests, no-match requests, and live-search requests.
