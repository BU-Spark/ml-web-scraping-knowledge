# Sales Knowledge MCP tool map

Our MCP server exposes nine read-only tools. Most retrieve stored evidence or organize it for a specific sales task. The client uses that evidence to write an answer and cite its sources. `get_source` lets the client open the stored passage behind a result.

## Current tools

| Tool | Inputs | What it returns |
|---|---|---|
| `get_sales_methodology` | `query` and optional search filters | Ranked, cited guidance on sales methods and processes, including discovery and qualification. |
| `get_segmentation_guidance` | `query` and optional search filters | Ranked, cited guidance on segmentation, territories, ideal customer profiles, and account tiers. |
| `get_enablement_practices` | `query` and optional search filters | Ranked, cited guidance on onboarding, coaching, training, and other enablement practices. |
| `get_source` | `identifier`, optional `identifier_type` and `limit` | The stored passage behind a knowledge unit, with its citation. Looks up by unit, chunk, document, or URL. A URL identifies a stored record. |
| `get_objection_handling` | `objection`, optional `entity`, `company_size`, and `limit` | Cited candidate practices from across categories that may address the objection. |
| `compare_approaches` | `question`, two to four distinct `approaches`, and optional `limit_per_approach` | A separate set of cited results for each approach. Returns `insufficient_evidence` if any approach has no results. |
| `map_value_drivers` | `customer_context`, `offering`, and optional `limit` | Candidate claims about what could create value for the customer, with source context, any reported outcome, and a citation. Each candidate is marked for review before applying it to the customer. |
| `audit_messaging_alignment` | `message`, `reference_query`, and optional `limit` | Cited reference claims and the words they share with the message. The overlap gives a reviewer something to inspect. |
| `score_adherence_metric` | `content` and one to twenty distinct literal phrases in `criteria` | The percentage of phrases found, with matching excerpts and offsets in the supplied text. Phrases carry equal weight, and a phrase can match even when the surrounding sentence negates it. This tool uses only the supplied text. |

The first three tools share the same search implementation. Each sets a different sales category and accepts optional `entity`, `topic`, `role`, `industry`, `company_size`, and `limit` fields. An active filter requires matching metadata on the stored result.

Search results pair a claim with an evidence quote and source details. Citations include unit, chunk, and document IDs, plus the source URL or file information, publisher, date, heading, and offsets where available. A search score measures how close a result is to the query in the embedding space. The citation shows what the source says. Assessing whether that guidance applies still requires judgment.

## Proposed standard for other knowledge systems

We’d start with two tools:

1. **`search_knowledge(query, filters?, limit?)`** returns ranked evidence with a claim or excerpt, a stable evidence ID, and a citation. Each collection defines the filters it supports. The response tells the caller when the search returns no results.
2. **`get_source(identifier, identifier_type?, limit?)`** returns the stored passage and its location in the source. The evidence ID from search gives the client a direct path to this lookup. Both tools apply the collection’s access rules.

Domain-specific tools can sit on top of that pair when they help agents route common questions. Our methodology, segmentation, and enablement tools already follow this pattern by setting a category on the shared search. The common citation fields would be a stable source ID, a title or name, and a supporting excerpt, with a locator such as a URL, file reference, or section where available.

For example, an internal IT knowledge assistant could search for “How do I request production access?” with an `access_management` category filter. The result could cite a handbook section and return an evidence ID. The assistant could pass that ID to `get_source` to read the surrounding passage and check which approval steps apply before answering.
