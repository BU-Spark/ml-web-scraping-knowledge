# Sales Knowledge MCP tool map

## Tool reference

| Tool | Required inputs | Optional inputs | What it returns |
|---|---|---|---|
| `get_sales_methodology` | `query` | Shared search filters | Ranked, cited guidance on sales methods and processes, including discovery and qualification. Searches the Sales Methodology and Process category. |
| `get_segmentation_guidance` | `query` | Shared search filters | Ranked, cited guidance on segmentation, territories, ideal customer profiles, and account tiers. Searches the Segmentation and Territory category. |
| `get_enablement_practices` | `query` | Shared search filters | Ranked, cited guidance on onboarding, coaching, training, and other enablement practices. Searches the Enablement Operations category. |
| `get_source` | `identifier` | `identifier_type="unit_id"`, `limit=5` | Looks up a stored passage and its citation by `unit_id`, `chunk_id`, `doc_id`, or `url`. |
| `get_objection_handling` | `objection` | `entity`, `company_size`, `limit=5` | Cited candidate practices from across categories that may address the objection. |
| `compare_approaches` | `question`, `approaches` (2–4 distinct names) | `limit_per_approach=3` | Separate sets of entity-filtered, cited evidence. Returns `insufficient_evidence` if any approach has no results. The client assesses the evidence and its context. The tool returns evidence groups without choosing a winner. |
| `map_value_drivers` | `customer_context`, `offering` | `limit=5` | Candidate value drivers with source claims, context, reported outcomes, and citations. Each candidate is marked `requires_review`. Review actual product capabilities before applying a claim, and use source-reported outcomes when discussing ROI. |
| `audit_messaging_alignment` | `message`, `reference_query` | `limit=5` | Cited reference claims and their shared words with the message. The tool uses case-insensitive word overlap and excludes common words using a short stop-word list. A reviewer assesses agreement or contradictions. |
| `score_adherence_metric` | `content`, `criteria` (1–20 distinct literal phrases) | None | A phrase coverage score with matching excerpts and offsets. Uses the supplied text alone and requires no database. |

### Search filters and input validation

The first three tools use the same search implementation with different categories. Their shared optional fields are `entity`, `topic`, `role`, `industry`, `company_size`, and `limit=5`. `topic` matches the stored topic. `entity` checks the topic, claim, or heading and treats MEDDIC and MEDDICC as aliases. Matching ignores case and escapes SQL `LIKE` wildcards.

Context filters match `role` to `context.who`, `industry` to `context.industry`, and `company_size` to `context.company_size`. An active filter requires matching metadata, which can reduce recall. Segment labels are matched as stored, with publisher-specific thresholds left to the reader. Result limits accept integers from 1 to 20. The tools reject empty strings and inputs that exceed their length limits.

### Phrase coverage scoring

The metric is `explicit_phrase_coverage`. The tool calculates `100 * matched phrases / supplied phrases` and rounds to two decimals. Phrases carry equal weight. Matching ignores case, collapses whitespace, and requires word boundaries. Results include exact excerpts and offsets in the trimmed input. A phrase can match in a negated sentence. This metric measures literal coverage alone. Evaluating meaning, sales adherence, effectiveness, or compliance would require a separate scoring contract and a sponsor-approved rubric.

## Responses and citations

Retrieval responses have `status` (`ok` or `no_results`), `results`, a
`message`, and an evidence caveat. Each result includes the claim, level/type,
context, outcome, tags, effective labels, cosine distance when searched, and a
citation (unit/chunk/document IDs, URL or file/title, publisher/date, heading/path,
evidence quote, and unit offsets). Offsets refer to `section.text`, not necessarily
to an exact quote span. `get_source` separately returns actual parent chunk text
and chunk offsets. Source lookup is bounded and can return multiple units from a
chunk; it is not full-document pagination. No-result messages can also mean missing
embeddings, active filters, or an unpopulated store. The server returns sanitized MCP tool errors for operational failures.

## Example tool calls

```json
{"query":"How should we qualify an enterprise opportunity?","entity":"MEDDICC","limit":3}
```

```json
{"identifier":"<unit_id returned by search>","identifier_type":"unit_id"}
```

```json
{"approaches":["MEDDICC","BANT"],"question":"How do they address qualification?"}
```

```json
{"content":"Ask the buyer about budget and timeline.","criteria":["budget","timeline","economic buyer"]}
```

The final example returns `score: 66.67`, `matched: 2`, `total: 3`, with the
matching excerpts for “budget” and “timeline.”

## Data model and retrieval

`database/migrations/001_init.sql` defines the current schema. Older project
notes describing numeric categories or a store awaiting commit predate it.

- `categories.name` is a text primary key. Seed names are `Sales Methodology and
  Process`, `Segmentation and Territory`, and `Enablement Operations`. The store
  can support additional names; the three category tools target the seeded names.
- `scrape_log` audits attempted URLs. It is not retrieval content, has no document
  foreign key, and can include failures without documents.
- `documents` represents public pages or internal files, with a category, access
  labels, metadata, and at least a URL or a source filename. It has no body text.
- `chunks` references a document with cascading deletion. It stores the source text,
  text section ID (`doc_id:section:n`), section/chunk indexes, heading hierarchy,
  confidence tags, labels, and character offsets into the original section.
- `units` references a chunk with cascading deletion. It stores `know_how` and `knowledge` levels. Supported types are `how_to`, `definition`, `statistic`, and `example`.
  Context is JSON (`who`, `industry`, `company_size`, `situation`); outcomes and
  dates can be absent. The unit's `section_id` is an integer section index, unlike
  the chunk's text section ID. Source URL/domain may be null for internal files.
- Embeddings are nullable `vector(384)`, generated by normalized
  `all-MiniLM-L6-v2`. Query embedding uses the same shared `embed.embed_texts`.
  A different model requires re-embedding and the appropriate migration, even
  when its dimension is also 384. Semantic chunk-boundary embeddings are separate.
- `served_units` joins all three content tables. Effective visibility is public
  only if the unit is external, both parents are public, and all three
  sensitivities are public. Otherwise visibility is internal. Effective sensitivity
  is the strictest of the three (`confidential` > `internal` > `public`).

### Search and source lookup

Search reads `served_units`, skips units with null embeddings, applies filters, and ranks candidates by exact cosine distance (`<=>`), with unit ID breaking ties. The current search uses neither an approximate index nor a relevance threshold. Distance measures similarity to the query. Check the passage for relevance and assess whether the source's guidance applies.

`get_source` joins the same view to `chunks` and reads stored passages without a query embedding or live URL fetch. A document must have a served unit to appear in a source lookup. Responses omit raw vectors, database URLs, and unrelated database fields.

## Serving policy

The Nov 14 decision in `CLAUDE.md` permits serving public and internal units without
login. This implementation follows it. Visibility/sensitivity and confidence tags
are retained in responses. The policy applies to the entire deployment. Set `MCP_ALLOWED_VISIBILITY=public` to narrow the entire endpoint; callers
cannot override it. Invalid policy values fail startup and retrieval.

Keep internal content, credentials, and logs containing source passages out of Git.
The MCP host-header allowlist protects against DNS rebinding. Authentication requires a separate control.

## Run locally

From the repository root, using the existing virtual environment:

```bash
.venv/bin/python -m pip install -r requirements.txt
# Set DATABASE_URL in exported variables or gitignored .env.
.venv/bin/python -m mcp_server.server
```

Connect an MCP client using Streamable HTTP to `http://127.0.0.1:8000/mcp`.
Apply migration 001 and load units before running retrieval queries. Tool listing and
phrase scoring work without Postgres or the embedding model. The module command
above warms up MiniLM before serving requests. When the server is created without
that warm-up, the first vector query loads the model. A cold load downloads MiniLM
if it is missing from the cache. Set `HF_HOME` to use a prepared cache. Model loading and DB work run outside the HTTP event loop.
Shared model loading/inference is serialized to avoid concurrent cold starts.

Environment variables:

- `DATABASE_URL`: existing store connection. The server keeps it out of responses and logs.
- `EMBED_MODEL`: must be `all-MiniLM-L6-v2` for this migration.
- `MCP_HOST`: bind address, default `127.0.0.1`.
- `PORT`: default `8000`; host platforms may supply it.
- `MCP_ALLOWED_HOSTS`: comma-separated host headers; defaults to localhost/loopback.
- `MCP_ALLOWED_VISIBILITY`: defaults to `public,internal`.

For a future hosted launch, bind `MCP_HOST=0.0.0.0`, allow the actual deployment
hostname in `MCP_ALLOWED_HOSTS`, configure `DATABASE_URL`, and provide enough RAM
for the model. A suitable launch command is `python -m mcp_server.server`.
Use a database role with SELECT access for the running retrieval service.

## Verification and remaining limits

Run `.venv/bin/python -m pytest tests`. New tests use synthetic records, fake
embeddings, and mocked database cursors. The HTTP test exercises MCP
initialization, discovery, and invocation via ASGI. These tests leave the shared database untouched.
Live pgvector execution, real-model retrieval relevance, corpus coverage, memory
fit on the selected host, and Salesforce-client connectivity require environment
validation. Existing live database/uploader tests require a disposable local DB.

## Proposed standard for other knowledge systems

We’d start with two tools.

1. **`search_knowledge(query, filters?, limit?)`** returns ranked evidence with a claim or excerpt, a stable evidence ID, and a citation. Each collection defines the filters it supports. The response tells the caller when the search returns no results.
2. **`get_source(identifier, identifier_type?, limit?)`** returns the stored passage and its location in the source. The evidence ID from search gives the client a direct path to this lookup. Both tools apply the collection’s access rules.

Domain-specific tools can sit on top of that pair when they help agents route common questions. Our methodology, segmentation, and enablement tools already follow this pattern by setting a category on the shared search. The common citation fields would be a stable source ID, a title or name, and a supporting excerpt, with a locator such as a URL, file reference, or section where available.

For example, an internal IT knowledge assistant could search for “How do I request production access?” with an `access_management` category filter. The result could cite a handbook section and return an evidence ID. The assistant could pass that ID to `get_source` to read the surrounding passage and check which approval steps apply before answering.
