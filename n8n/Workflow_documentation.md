## Proof of concept (PoC) in n8n for Olive 
> OpenAI-powered agent intelligently routes user requests—deciding whether to query your embedded RevenueBase dataset 
(FashionBrandBerlin), search the live web via Tavily, or ask clarifying questions—you can implement an AI Agent with Tools pattern.

## 1. High-Level Technical Architecture

[ Chat / Webhook Trigger ]
        │
        ▼
[ AI Agent Node (OpenAI GPT-4o-mini / GPT-4o) ]
        │
        ├──> (Tool 1) Vector Store Tool ──> [ Pinecone / n8n Vector Store ] (Queries FashionBrandBerlin RAG)
        ├──> (Tool 2) Tavily API Tool    ──> [ Tavily Search API ] (Live web discovery)
        └──> (Tool 3) Direct Response    ──> [ Ask Clarifying Questions ]
        │
        ▼
[ Respond to Webhook / Chat Output ]
## 2. n8n Node Sequence & Configuration
Node 1: Trigger
Node Type: When Chat Message Received (or Webhook if you are building a custom frontend).

Purpose: Captures the shopper's natural language input (e.g., "Looking for sustainable linen shirts in Berlin under 150€").

Node 2: AI Agent (The Core Router)
Node Type: Advanced AI -> AI Agent

Agent Type: Tool Calling Agent (or Conversational Agent).

Parameters:

Prompt / System Message:

You are Olive, a sassy, friendly personal shopper for local fashion brands in Germany. Analyze the user's request. Decide whether you need to search the local brand database (FashionBrandBerlin), search the live web via Tavily for fresh brand information, or ask the user clarifying questions if their style/budget/location preferences are unclear. Never invent brands; rely strictly on retrieved tool data.

Connected Model: OpenAI Chat Model (using gpt-4o-mini or gpt-4o, connected to your EU OpenAI project endpoint).

Node 3: Vector Store Tool (RAG over FashionBrandBerlin)
Node Type: Vector Store Tool (connected as a sub-node to the AI Agent).

Underlying Vector Store: Pinecone (configured with your EU index and OpenAI text-embedding-3-small embeddings) or n8n's native memory vector store loaded with your CSV data.

Tool Name / Description: search_local_brands

Description: "Searches the curated database of Berlin and German fashion brands, including descriptions, categories, websites, and pricing ranges from RevenueBase."

Node 4: HTTP Request Tool (Tavily Search)
Node Type: HTTP Request Tool (or custom tool connected to the agent).

Tool Name / Description: tavily_web_search

Description: "Performs a live web search using Tavily API to find independent German clothing brands, news, or specific boutique websites when local database matches are insufficient."

Configuration: Calls [https://api.tavily.com/search](https://api.tavily.com/search) with your Tavily API key and parameters (query, search_depth="advanced").

Node 5: Memory (Optional for PoC)
Node Type: Window Buffer Memory (connected to the AI Agent).

Purpose: Maintains conversation context so Olive remembers previous turns if the user refines their style or budget.

3. Step-by-Step PoC Execution Flow in n8n
Ingest & Embed CSV Data (Preparation Step): Before running the chat agent, create a simple helper workflow or script that reads your FashionBrandBerlin CSV, chunks rows into descriptive text documents (combining COMPANY_NAME_ORG, ABOUT_US_ORG, CITY_ORG, SPECIALTIES_ORG, WEBSITE_ORG), embeds them using OpenAI text-embedding-3-small, and upserts them into your Pinecone EU index.

User Input: The shopper sends a message to the n8n webhook/chat trigger.

Agent Evaluation: The OpenAI model inspects the prompt and decides:

Scenario A (Database Match): Calls the Vector Store Tool to query Pinecone for Berlin brands matching the user's criteria.

Scenario B (Live Search / Expansion): Calls the Tavily Tool if looking for recent brand updates or alternative local sources.

Scenario C (Ambiguous Request): Skips tools and responds directly, asking for clarification on city or budget.

Response Delivery: The final formatted, grounded response is returned to the user.