# Olive — GDPR Documentation

**Document status:** MVP working record
**Assessment date:** 2 December 2026
**Scope:** Olive local personal shopper, including the Streamlit app, LangGraph agent, catalogue enrichment, reviewer workflow, and observability
**Controller:** Olive operator (legal entity and contact to be confirmed)
**DPO/privacy contact:** To be appointed or documented if required

> This is a GDPR implementation record, not legal advice. The controller must confirm the legal bases, retention periods, vendor roles, and transfer mechanisms with its DPO or counsel before production launch.

The record follows the GDPR principles of lawfulness, fairness, transparency, purpose limitation, data minimisation, storage limitation, security, and accountability. It should be read with [eu_ai_act_compliance.md](eu_ai_act_compliance.md) and the product architecture documentation. The primary references are [GDPR Regulation 2016/679](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/) and the EDPB’s [Guidelines 07/2020 on controllers and processors](https://www.edpb.europa.eu/documents/guideline/guidelines-072020-on-the-concepts-of-controller-and-processor-in-the-gdpr_en).

## 1. Data flow map

```mermaid
flowchart LR
    U[User] -->|messages, optional outfit image, city/budget/preferences| APP[Streamlit Olive app]
    APP -->|conversation state and tool calls| LG[LangGraph agent]
    LG -->|prompt and conversation context| OA[OpenAI ChatGPT model]
    LG -->|product query and embeddings| PC[Pinecone mvp-olive]
    APP -->|optional traces and errors, with redaction policy| LS[LangSmith]
    R[Reviewer] -->|brand submission / enrichment trigger| APP
    APP -->|brand website URL| FC[Firecrawl]
    FC -->|product names, prices, URLs, images| EN[Enrichment script]
    EN -->|embeddings and product metadata| OA2[OpenAI embeddings]
    EN -->|product vectors; brand freshness update| PC
    APP -->|links/images from catalogue| B[Brand websites / CDN]
    U -->|rights, complaints, deletion requests| CTRL[Olive privacy contact]
    CTRL -->|access/delete/correct/export workflow| STORES[Relevant vendors and Olive logs]
```

### Flow notes and boundaries

- **User input:** messages may contain preferences, location, budget, body or style descriptions, and free-text personal information. Outfit images are optional and must not be used for face identification, emotion recognition, or protected-trait inference.
- **Conversation processing:** Olive sends the minimum context needed for the requested response to the configured model provider. The operator must confirm provider retention and data-use settings and must not place secrets or unnecessary personal data in prompts.
- **Checkpointing:** `MemorySaver` supports the active conversation process. The deployment must document whether checkpoints are process-local only, persisted externally, or discarded at session end. No production assumption should be made that in-memory state is a compliant long-term retention store.
- **Catalogue path:** product and brand records in Pinecone are catalogue data. A URL may lead to a brand-controlled website or CDN outside Olive’s control; the user should understand that third-party privacy terms may apply when they follow it.
- **Enrichment path:** the reviewer-triggered process reads brand websites and sends URLs/content to Firecrawl, extracts product data, creates embeddings, and writes product metadata to Pinecone. It must not scrape user data or unrelated personal pages.
- **Observability:** LangSmith traces can contain prompts, tool arguments, and model outputs. Tracing must be configured deliberately, with redaction or disabled payload capture where full content is not necessary.
- **Deletion propagation:** a user deletion request must identify all places where that user’s data could exist: active session/checkpoint, application logs, LangSmith traces, support records, and any vendor retention layer. Catalogue records are normally not user data, but a user identifier must never be embedded in catalogue vectors.

## 2. Processing activities register

The legal bases below are proposed starting points. The controller must document its legitimate-interest assessment where legitimate interests are used and must not treat consent as a catch-all basis.

| Activity / data | Purpose | Proposed legal basis | Retention | Recipients / access |
|---|---|---|---|---|
| Chat messages, preferences, city, budget, generated answers | Provide the requested personal-shopping conversation | Art. 6(1)(b) where necessary to provide a user-requested service; otherwise Art. 6(1)(f) with balancing test | Active session only by default; delete conversation content after 30 days unless the user requests earlier deletion or a documented support/legal need applies | Olive operators; OpenAI as processor/provider subject to contract and settings; hosting provider |
| Optional outfit/inspiration image | Provide style-context recommendations | Explicit consent, Art. 6(1)(a), for the optional upload; do not make upload a condition of using text chat | Process transiently; delete within 24 hours or immediately after the recommendation unless the user explicitly saves it | Olive application/runtime; model provider only if needed for the requested analysis; no face-recognition vendor |
| Conversation checkpoint and session identifier | Continue a conversation and prevent accidental state loss | Art. 6(1)(b) or Art. 6(1)(f), depending on the final service model | Session duration; if persisted, maximum 30 days and documented deletion job | Olive hosting/storage; no use for unrelated analytics |
| Product/brand catalogue metadata, URLs, prices, images, city | Search and display local products and brands | Art. 6(1)(f) for operating a catalogue, subject to source terms and rights; Art. 6(1)(b) if supplied by a participating brand | Until replaced, withdrawn, or stale; review at least every 14 days for enriched records | Pinecone; Firecrawl; OpenAI embeddings; Olive operators; brand websites when links are opened |
| Brand submission: name, website, city, submitter contact if collected | Review a brand and populate catalogue | Art. 6(1)(b) for participating brands or Art. 6(1)(f) for a business-submission workflow; consent only for optional marketing | Submission record until decision plus 12 months; delete rejected submitter contact sooner if not needed | Olive reviewer/admin; Firecrawl for the submitted website; hosting provider |
| Firecrawl scrape request and extracted product data | Enrich the catalogue from a brand’s public website | Same basis as catalogue operation; use only necessary public data and respect site terms/robots and contract | Raw scrape response: discard after extraction/quality check; normalized product data until stale/withdrawn | Firecrawl; Olive enrichment job; Pinecone; OpenAI embeddings |
| LangSmith traces, errors, metrics | Debugging, safety review, performance, and incident investigation | Art. 6(1)(f), documented balancing test; consent is not required for strictly necessary security/debugging, but users must be informed | Redacted metadata 30 days; full payloads disabled by default or maximum 7 days for approved incidents | Restricted Olive engineering/support; LangSmith as processor/provider under contract |
| Reviewer authentication and audit events | Restrict enrichment and record administrative actions | Art. 6(1)(f) and, where applicable, Art. 6(1)(c) for security/accountability | Authentication events 12 months; audit events 24 months or shorter if not needed | Olive administrators; hosting/security provider |
| Privacy requests, complaints, and incident records | Verify identity, respond to rights requests, and demonstrate compliance | Art. 6(1)(c) and Art. 6(1)(f) | Request file 3 years after closure; legal holds may require longer documented retention | Privacy contact, counsel, supervisory authority where required |

### Register controls

- Confirm the controller’s identity, establishment, target countries, and whether children are likely to use Olive.
- Publish a layered privacy notice before collection, including purposes, legal bases, recipients, international transfers, retention, rights, and automated/AI interaction information.
- Do not use chats, images, traces, or brand submissions for model training, advertising, or unrelated profiling unless a separate lawful purpose and notice are approved.
- Maintain a Record of Processing Activities with owners, systems, data categories, processor contracts, and security measures.
- Review retention at each release; automatic expiry is preferable to manual deletion.

## 3. Short DPIA for the highest-risk processing

### DPIA trigger and scope

The highest-risk activity is optional analysis of outfit images combined with free-text style preferences and external AI processing. A second material risk is sending chat content and traces to external vendors. The controller should complete a formal DPIA if the final implementation involves systematic monitoring, large-scale processing, vulnerable users, biometric processing, or high-risk profiling. This short DPIA is the MVP screening and should be signed off before public launch.

### Necessity and proportionality

The image is not necessary for text-based recommendations. It should be optional, separately explained, processed only for the requested style analysis, and deleted promptly. Olive must use coarse style attributes rather than identify the person or infer health, ethnicity, age, gender identity, emotion, or other sensitive/protected attributes. Users must receive useful text-only service when they decline.

### Risk assessment and mitigations

| Risk to individuals | Likelihood / impact | MVP mitigation | Residual risk / owner |
|---|---|---|---|
| Image or chat reveals sensitive information | Medium / High | Explicit optional upload; data minimisation; no sensitive-attribute inference; short retention; access controls | Medium; Product + Privacy |
| Vendor retains or reuses prompts/images | Medium / High | Processor contracts; provider privacy settings; no training/secondary use; transfer assessment; redaction; deletion requests | Medium until contracts are verified; Privacy |
| Unauthorized access to conversations/images | Medium / High | TLS, secret management, least privilege, reviewer MFA where available, no raw payloads in logs, incident response | Low/Medium; Engineering |
| Incorrect or discriminatory recommendation | Medium / Medium | Catalogue grounding, evaluation set, user control, no high-impact decisions, report/appeal route | Medium; Product |
| Persistent traces expose a user or prompt | Medium / High | Disable full-payload tracing by default; redact identifiers; short TTL; restricted access | Low/Medium; Engineering |
| External brand URL or image tracks the user | Medium / Medium | Warn that external sites have their own policies; avoid proxying unnecessary identifiers; do not embed third-party tracking in Olive UI | Medium; Product |
| Child or vulnerable person uploads an image | Low/High | Confirm target age group; no targeted profiling; add age-appropriate notice and escalation; consider blocking image uploads for minors | To be confirmed; Product + Counsel |

### DPIA decision and actions

**Provisional decision:** acceptable for a controlled MVP only if outfit images are optional, not biometric, not used to infer sensitive traits, not retained beyond the short period, and vendor contracts/transfers are verified. The controller should not launch image analysis until the following are complete:

1. Decide and document the controller/processor role for every vendor.
2. Configure provider data-use and retention settings and sign Article 28 agreements where applicable.
3. Implement image deletion and test deletion propagation.
4. Add a clear image consent/notice and text-only fallback.
5. Redact or disable full LangSmith payloads and test access controls.
6. Run bias, safety, prompt-injection, and sensitive-attribute refusal tests.
7. Reassess if Olive stores images, creates user profiles, serves children, or introduces identity/biometric features.

## 4. Data subject rights support

Olive should expose a privacy contact in the app and privacy notice. Requests should be logged, identity-checked proportionately, fulfilled without undue delay and generally within one month, and extended only where legally permitted. The team should not require a user to explain why they want access or deletion.

### Supported request workflow

1. Receive the request through the privacy email/form and create a request ID.
2. Verify identity using the account/session information already held; do not collect excessive new identity data.
3. Locate the data using session ID, account ID, email, or another documented identifier.
4. Search the app store/checkpoint, application logs, LangSmith, support records, and relevant vendor consoles/APIs.
5. Apply the request: access/export, correction, deletion, restriction, objection, or portability. Record exemptions and reasons.
6. Propagate deletion or correction to processors and confirm completion; preserve only a minimal legal/audit record.
7. Reply in clear language and record date, scope, systems checked, outcome, and escalation route.

### Rights matrix

| Right | MVP support |
|---|---|
| Information | Layered privacy notice and AI/vendor disclosure at collection |
| Access | Human-readable export of chat, stored preferences, image metadata, and relevant trace metadata, subject to rights of others and trade secrets |
| Rectification | Correct account/contact data and brand submission data; catalogue corrections follow the brand/source workflow |
| Erasure | Delete user conversation, image, checkpoint, trace, and support data where no overriding legal basis applies |
| Restriction | Stop enrichment/analytics use while a dispute or legal-basis review is pending |
| Objection | Support objection to legitimate-interest processing, including non-essential tracing or profiling |
| Portability | Provide user-provided data in a structured, commonly used, machine-readable format where Art. 20 applies |
| Automated decisions | Olive provides recommendations, not decisions with legal or similarly significant effects. Do not introduce such decisions without a new assessment and required safeguards |
| Complaint | Provide supervisory-authority contact details, normally the authority for the controller’s main establishment or the user’s location as applicable |

## 5. Third-party and cross-border transfers

### Vendor register and role questions

| Vendor / destination | Data potentially sent | Provisional role | Required evidence before production |
|---|---|---|---|
| OpenAI API / model hosting | Prompt context, messages, optional image content if enabled, embedding text | Processor or independent provider role to confirm from contract and use case | DPA/Art. 28 terms where applicable, subprocessor list, retention/training settings, transfer mechanism, deletion process, security documentation |
| Pinecone `mvp-olive` | Product/brand catalogue, embeddings, URLs, city, prices; no user identifiers by design | Processor if storing on Olive’s instructions | Hosting region, DPA, subprocessor list, access controls, deletion/update API, transfer mechanism |
| Firecrawl | Brand URLs and scrape content; potentially personal data accidentally present on public pages | Processor/service provider only for instructed enrichment, subject to contract | DPA, region/subprocessors, retention, no unrelated use, deletion support, website-use controls |
| LangSmith | Traces, prompts, tool arguments, outputs, errors, metadata | Processor/observability provider if configured for Olive | Payload redaction, retention, DPA, region/subprocessors, transfer mechanism, restricted access |
| Application/cloud hosting | App session, logs, reviewer credentials, configuration, possibly transient images | Processor | DPA, region, encryption, backups, access and deletion controls, incident terms |
| Brand websites/CDNs | User follows product or brand link; browser may disclose normal request data directly to the site | Independent third-party controller | Do not claim Olive controls the brand site; disclose external-site processing and avoid unnecessary tracking/referral parameters |

### Cross-border transfer controls

Before sending personal data outside the EEA, the controller must identify the destination and transfer route, then document one of the GDPR Chapter V mechanisms: an adequacy decision where available, or appropriate safeguards such as the European Commission’s Standard Contractual Clauses, plus any required transfer impact assessment and supplementary measures. A vendor’s generic privacy statement is not by itself a completed transfer assessment.

Minimum controls:

- prefer EEA processing regions and disable international transfer where the service supports it;
- map each vendor and subprocessor location, not just the vendor headquarters;
- execute DPAs and SCCs/other valid safeguards before production processing;
- assess government-access and onward-transfer risks and record supplementary encryption, minimisation, pseudonymisation, and access controls;
- avoid sending outfit images and full conversations when a redacted or structured request is sufficient;
- test vendor deletion, incident notification, and data-subject request support; and
- review the transfer register when a vendor changes model, region, subprocessor, or terms.

## 6. Open actions and approval gates

1. Name the legal controller, privacy contact, and any DPO requirement.
2. Confirm each processor/controller role and sign the required agreements.
3. Decide whether chat history is session-only or persisted; implement the stated expiry.
4. Configure image handling as optional, short-lived, and non-biometric.
5. Configure LangSmith redaction and retention before enabling production tracing.
6. Publish the privacy notice and rights request channel.
7. Complete the transfer register and vendor transfer impact assessments.
8. Complete and sign the DPIA screening before image analysis or public launch.
9. Test access, deletion, correction, restriction, objection, and export end to end.
10. Review this document after any material change to model, vendor, storage, image processing, user population, or profiling purpose.
