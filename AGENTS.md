# Project: Olive — AI Local Personal Shopper (MVP)

Build the complete Python application for **Olive**, an EU-compliant, sassy AI personal shopper for independent German fashion brands. 
Keep the codebase clean, modular inside an `olive/` package, and built with **LangGraph**, **LangChain**, **OpenAI (EU endpoint)**, **Pinecone**, **Firecrawl**, **pgeocode**, and **Streamlit**.

## 1. Environment & Configuration (`olive/config.py`)
Load all environment variables from `.env`:
- `OPENAI_API_KEY` & `OPENAI_BASE_URL` (EU residency endpoint)
- `PINECONE_API_KEY`, `PINECONE_ENVIRONMENT` (EU region), `PINECONE_INDEX_NAME="mvp-olive"`
- `FIRECRAWL_API_KEY` (Mandatory for product/price extraction)
- `TAVILY_API_KEY` (For brand discovery & URL lookup)
- `LANGSMITH_TRACING="true"`, `LANGSMITH_ENDPOINT="https://eu.smith.langchain.com"`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT="olive-mvp-eu"`
- `COHERE_API_KEY` (Fallback chat model)
- `REVIEWER_PASSWORD`

## 2. Offline Ingestion & Multimodal RAG Pipeline (`olive/ingest.py`)
Create an ETL ingestion script that runs as a batch job (do NOT bake the CSV into Docker):
1. **Fetch CSV from GitHub:** Download the raw CSV directly via `pandas.read_csv("https://raw.githubusercontent.com/fmeray/Olive-AI-Local-Personal-Shopper/main/data/FashionBrandsBerlin-RevenueBase.csv")`.
2. **Pre-Geocode (Keep for v2):** Use `pgeocode.Nominatim` on each brand's postal code and country code to compute `latitude` and `longitude`. Save these coordinates in the brand metadata/database for v2, even though no map is rendered in the MVP UI.
3. **Brand-Level Embedding:** For each row, format the brand's profile (`brand_name`, `city`, `website`, `specialties`, `about_us`, `revenue_range`). Embed using OpenAI `text-embedding-3-small` (1536 dims) and upsert to Pinecone index `mvp-olive` with metadata:
   - `doc_type`: `"brand"`
   - `brand_name`, `city`, `website`, `latitude`, `longitude`
4. **Mandatory Firecrawl Product Extraction:** For each brand's `website`, use the **Firecrawl API** (`/extract` with a Pydantic schema) to crawl their shop/collection pages and extract structured product items:
   - `product_name` (str)
   - `price` (float)
   - `currency` (str, default "EUR")
   - `product_url` (str)
   - `image_url` (str)
   - `style_description` (str)
5. **Product-Level Embedding (Separate Chunks for Advanced RAG):** Embed each extracted product separately using `text-embedding-3-small` and upsert to the same `mvp-olive` index with rich metadata for hybrid/filtered retrieval:
   - `doc_type`: `"product"`
   - `brand_name`, `city`, `product_name`, `price`, `currency`, `product_url`, `image_url`, `website`

## 3. LangGraph Agent & Sassy Persona (`olive/agent.py`)
Build a stateful LangGraph agent using `gpt-4o-mini` (with `.with_fallbacks([cohere_llm])` on text chat):
- **System Prompt & Persona (CRITICAL):** 
  - You are **Olive**, a sassy, witty, stylish, and decisive personal shopper for local German fashion brands.
  - **NEVER sound robotic.** Ban phrases like *"As an AI"*, *"Based on the provided context"*, *"Here are some options that might suit your needs"*, or *"I would be happy to help you with that"*. Speak like a sharp, fashion-savvy best friend in Berlin.
  - **Decision Rules:**
    1. If the user's request is too vague (missing style, vibe, occasion, or budget), ask **1 or 2 short, punchy clarifying questions** BEFORE calling search tools.
    2. Never invent a brand or product. Only recommend items retrieved from Pinecone (`mvp-olive`).
    3. Reply in the user's language (German or English).
- **Multimodal Vision Flow:**
  - If the user uploads an image alongside or without text, pass the image to `gpt-4o-mini` Vision to extract garment type, color, fabric, fit, and aesthetic keywords. Use those keywords to query Pinecone (`doc_type="product"` and `doc_type="brand"`).
- **Tools:**
  1. `search_catalog(query: str, city: str = None, max_price: float = None, doc_type: str = None)`: Queries Pinecone `mvp-olive` using metadata filters and returns structured JSON containing matched brands, specific products, prices, `image_url`, `product_url`, and brand `website`.
  2. `submit_brand(name_or_url: str, city: str = None, submitted_by: str = "customer")`: Checks for duplicates, uses Tavily + Firecrawl in the background to generate a 3-bullet Reviewer Executive Summary, and saves the candidate to a `review_queue.json` (or SQLite/Postgres table).

## 4. Creative Split-Screen Streamlit UI (`app.py`)
Build a two-column Streamlit interface (`st.columns([1.2, 1])`) with zero custom HTML/JS boilerplate:
- **Left Column — Olive Chat & Multimodal Input:**
  - Clean chat interface (`st.chat_message`) supporting both text input and image file uploads (`st.file_uploader` / `accept_file=True`).
  - Displays uploaded user outfit photos cleanly in the chat bubble.
- **Right Column — Creative "Brand Lookbook & Live Storefront" Showcase (Replaces Map):**
  - Whenever Olive recommends brands or products in the latest turn, dynamically populate the right column with an interactive showcase:
    - **Product Cards:** Render `st.container(border=True)` cards displaying the product image (`st.image(image_url)`), product title, formatted price tag (`€XX.XX`), brand badge, and a direct `"Shop Item ↗"` link button (`st.link_button`).
    - **Live Website Embed / Preview:** Include a brand selector (`st.selectbox` or tabs for each recommended brand) that renders an interactive live preview of the chosen brand's website directly inside the app using `st.components.v1.iframe(brand_website, height=550, scrolling=True)` (with a graceful fallback card + direct link if a brand's site blocks iframe `X-Frame-Options`).
- **Sidebar — Password-Protected Reviewer Queue:**
  - A simple password input (`REVIEWER_PASSWORD`). When unlocked, displays pending brand suggestions with their AI-generated 3-bullet executive summary and **Approve** (triggers Firecrawl + Pinecone embed) / **Reject** buttons.

## 5. Deliverables to Generate
Generate the full directory structure and complete, runnable code for:
1. `requirements.txt`
2. `.env.example`
3. `olive/config.py`
4. `olive/ingest.py` (including Pinecone `mvp-olive` index auto-creation if missing, `pgeocode` pre-geocoding, and Firecrawl extraction)
5. `olive/agent.py` (LangGraph workflow, structured outputs, vision analyzer, sassy prompt)
6. `app.py` (Split-screen Streamlit app with Chat + Live Brand Lookbook/Website Embed + Reviewer Queue)