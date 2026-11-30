# Olive market validation and discovery intelligence dashboard

## Purpose

This Power BI dashboard supports Olive's market validation and brand-discovery strategy. It brings together evidence about shopper preferences, textile production, quality drivers, discovery bottlenecks, and the channels through which shoppers find brands.

The report is an analysis and prioritisation aid. It is not a live Olive recommendation feed, sales dashboard, or proof that a brand has been approved for the catalogue. Claims shown in the report should be checked against the evidence ledger and the source material before being used externally.

## Files

| File | Description |
|---|---|
| `dashboard.pbix` | Editable Power BI report and data model. |
| `dashboard.pdf` | Two-page static export for sharing or review. |
| `dashboard_documentation.md` | This guide. |

Open the `.pbix` file in Power BI Desktop to inspect the model, interact with slicers, and refresh or replace source data. The PDF is a point-in-time export and does not respond to filters.

## Report layout

### Page 1 — Fiber gap and quality drivers

This page compares consumer preference with global production by fiber category and shows the quality drivers used in the analysis. It also includes Olive's positioning callout and buttons for switching the displayed view.

Key visuals:

- **Fiber Gap:** clustered columns for `GenZ_Preference` and `Global_Production`, grouped by fiber category.
- **Quality Drivers:** comparison of agreement values by driver.
- **Summary cards:** headline findings such as the natural-fiber preference.
- **View buttons:** switch between the Fiber Gap and Quality Drivers views.

Use this page to identify categories where shopper interest and production appear misaligned. A gap is directional evidence for research prioritisation; it is not a demand forecast.

### Page 2 — Discovery channels and evidence

This page describes how brands are discovered and highlights the structural visibility problem Olive is intended to address.

Key visuals:

- **Search Channels:** donut chart showing each channel's share.
- **LLM bias cards:** explanatory cards about why general-purpose LLMs can miss smaller local brands.
- **Research pillar slicer:** filters the evidence by `Research_Pillar`.
- **Evidence ledger:** supporting findings and values used in the dashboard.

Use this page to connect the market problem to Olive's discovery workflow and to trace a headline back to its documented evidence.

## Data model

The report definition contains these principal analytical tables:

| Table | Main fields / measures | Use |
|---|---|---|
| `Fiber_Gap` | `Category`, `GenZ_Preference`, `Global_Production`, `Sort_Order` | Compares preference with production by fiber category. |
| `Quality_Drivers` | `Driver`, `Agreement` | Shows the factors associated with perceived quality. |
| `Discovery_Bottleneck` | `Metric`, `Value` | Quantifies discovery and visibility constraints. |
| `Search_Channels` | `Label`, `Share` | Shows the relative contribution of discovery channels. |
| `Sheet1` | headline cards, callouts, and evidence-ledger content | Supplies presentation text and summary findings. |

`Sort_Order` controls the intended category order and should be preserved when replacing data. Percentages should be stored consistently as decimal values in the model and formatted as percentages in the report.

## How to use the dashboard

1. Start on Page 1 and compare the two Fiber Gap series rather than reading either series in isolation.
2. Use the view buttons to move between the fiber comparison and quality-driver context.
3. Open Page 2 and select a `Research_Pillar` when investigating a specific evidence area.
4. Read the evidence ledger before repeating a headline in a presentation or product decision.
5. Export to PDF only after checking that the intended filter state is visible; PDF exports do not preserve interactivity.

## Interpretation and limitations

- The report is descriptive and strategic. It does not establish causation.
- “Preference,” “agreement,” “share,” and “production” are different measures and must not be compared as though they had the same denominator.
- Small or local brands may be underrepresented in external datasets; the dashboard is intended to expose that discovery problem, not eliminate it statistically.
- A channel share describes the source mix in the underlying research, not Olive's current traffic or conversion performance.
- Evidence and dates should be reviewed whenever the source research changes. The PDF export should be regenerated after a model or visual update.
- Data privacy requirements still apply: do not add shopper-identifying information to the report or its source files.

