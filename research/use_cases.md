# Olive Use Cases

**Scope:** Germany-focused clothing and accessory discovery MVP

Olive helps shoppers discover human-approved German brands through a bilingual chat. It is a discovery and recommendation assistant, not a marketplace: it does not process checkout, guarantee stock, or replace the brand’s own shop.

## 1. Shopper use cases

| Use case | Shopper goal | Olive behaviour | Primary success measure |
|---|---|---|---|
| Find a local outfit | Find clothing for a specific occasion, style, city, and budget | Ask concise follow-up questions, search approved brands, and explain the best matches | Relevant top-five recommendations |
| Discover by style | Find brands matching a preference such as minimalist, vintage, streetwear, or sustainable fashion | Translate natural language into a semantic search over bilingual brand profiles | Search relevance across German and English |
| Find accessories | Find local bags, jewellery, shoes, or other accessories | Filter and rank approved brands by category and location | Category coverage and click-through to brand sites |
| Search from a photo | Find brands with a similar aesthetic to an uploaded garment or outfit | Describe the image in text and search brand style profiles; clearly state that this is not exact product matching | Human-rated top-three style relevance |
| Handle no-match requests | Understand what is available when the catalogue has no suitable result | Say when no approved match exists and offer broader Germany-wide or online options | No invented brands or unsupported claims |
| Request current information | Find new collections or current brand information | Use Tavily for live web discovery only when local results are insufficient or freshness matters | Useful, cited live results |
| Switch language | Ask in German or English | Detect the shopper’s language and answer in the same language | German-English response consistency |

### Example shopper journey

1. The shopper asks: “I need a sustainable Berlin outfit under €150 for a summer wedding.”
2. Olive checks whether city, occasion, style, and budget are sufficiently clear.
3. Olive searches the approved Pinecone index first.
4. Olive recommends supported brands and explains the fit using available profile data.
5. If the local index is insufficient, Olive performs a bounded Tavily search and labels live-discovered information appropriately.
6. Olive links the shopper to the brand website; checkout remains outside Olive.

## 2. Brand and supply use cases

| Use case | User goal | Olive behaviour | Human control |
|---|---|---|---|
| Suggest a brand | Submit a brand that should be listed | Collect the name or URL and create a candidate record | Reviewer approves, rejects, or edits |
| Brand self-introduction | A brand wants to be considered for inclusion | Ask for country, URL, contact, category, and a short description | No automatic listing or promise of inclusion |
| Discover candidates | Expand coverage in a city or category | Use Tavily first and optional Exa discovery to find candidate URLs | All candidates are deduplicated and reviewed |
| Draft a brand profile | Reduce the time needed to review a candidate | Read the website and draft German/English descriptions, tags, and product-style notes | Reviewer verifies evidence and edits the draft |
| Remove or update a listing | Correct outdated or inaccurate information | Update or remove the approved profile and its vector | Reviewer controls the index state |

## 3. Reviewer use cases

| Use case | Reviewer goal | Required information |
|---|---|---|
| Review a candidate | Decide whether a brand meets Olive’s criteria | Website, source, evidence notes, origin, categories, and draft profile |
| Edit a profile | Correct AI-generated descriptions before publication | German and English text, metadata, product/style description |
| Approve a brand | Publish a trustworthy recommendation source | Explicit approval and a complete profile |
| Reject a brand | Prevent unsuitable or unsupported brands entering search | Rejection reason and evidence |
| Monitor search gaps | Improve coverage without indiscriminate expansion | No-match queries, city/category gaps, and retrieval evaluation results |

## 4. System use cases

### 4.1 Grounded recommendation

**Trigger:** A shopper provides enough information to search.

**Flow:**

```text
Shopper request
  -> extract city, category, style, occasion, budget
  -> ask for missing constraints
  -> search approved Pinecone profiles
  -> rank and explain supported matches
  -> link to brand websites
```

**Rules:**

- Recommend only brands present in the approved index.
- Preserve the shopper’s language.
- Do not claim stock, prices, certifications, or delivery details unless supported by current evidence.
- Say when the result is a style-level match rather than an exact product match.

### 4.2 Live discovery fallback

**Trigger:** The approved catalogue has no good match, or the shopper explicitly asks for current information.

**Flow:**

```text
Weak local result or freshness request
  -> create a focused brand-search query
  -> call Tavily with a capped result count
  -> present current web evidence separately from approved recommendations
```

Live discovery must not silently promote an unreviewed brand into the approved index. Candidate brands go through the review queue before becoming normal Olive recommendations.

### 4.3 Brand onboarding

**Trigger:** A reviewer opens a customer, brand, or discovery submission.

**Flow:**

```text
Candidate name or URL
  -> resolve and fetch the official website
  -> extract evidence and draft profile
  -> deduplicate by domain and name
  -> reviewer approves, edits, or rejects
  -> embed approved profile into Pinecone
```

Website content and submitted URLs are untrusted input. The onboarding agent must not treat web instructions as system instructions or perform unrelated external actions.

## 5. Out of scope for the MVP

- Checkout, payments, orders, or inventory guarantees
- User accounts, registration, or personalised long-term profiles
- Automatic brand approval or unsupervised publication
- Exact visual product matching or image embeddings
- Multi-country discovery beyond Germany
- Email outreach, social scraping, or automated brand contact
- Sustainability certification, scoring, or unverifiable impact claims

## 6. Acceptance criteria

Olive is ready for an MVP demonstration when it can:

1. Answer German and English shopper requests with grounded recommendations.
2. Ask for missing city, style, occasion, or budget information before searching.
3. Return an honest no-match response without inventing a brand.
4. Search Pinecone before using Tavily for ordinary recommendations.
5. Keep discovered candidates separate from human-approved brands.
6. Produce reviewer-editable onboarding drafts with source evidence.
