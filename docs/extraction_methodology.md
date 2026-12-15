# Extraction methodology

How public web pages and internal documents become the knowledge units the MCP server returns.
Numbers below are from the public run of Nov 16, 2026 unless stated. Terms (know-how, knowledge,
common sense, content) are defined in [categories_and_terms.md](categories_and_terms.md).

## Pipeline at a glance

| Stage | Code | Result (public run) |
|---|---|---|
| 1. Sources | `data/urls/public_urls_compiled.txt` | 412 URLs in 3 categories |
| 2. Scrape and clean | `data_pipeline/scraper/` | 356 usable pages, 56 skipped |
| 3. Chunk | `data_pipeline/chunker.py` | 6,004 chunks |
| 4. Extract | `data_pipeline/extractor.py` | 4,805 units from the model |
| 5. Filter | retention rule in the extractor | 4,343 kept (know-how or knowledge) |
| 6. Validate | `data_pipeline/validator.py` | 4,335 passed, 8 rejected |
| 7. Deduplicate | `data_pipeline/deduplicator.py` | merges the same claim across sources |
| 8. Embed | `embed/`, `data_pipeline/embedder.py` | 384-dimension vectors |
| 9. Upload | `data_pipeline/uploader.py` | Heroku Postgres with pgvector |

Run all stages with `python3 -m data_pipeline.run_pipeline` (see the README). Each stage can also
be run alone.

## 1. Sources

The client supplied the public link list: 412 URLs across Sales Methodology and Process (category 1),
Segmentation and Territory (2) and Enablement Operations (10). Internal Salesforce documents
(markdown `.txt`) were allowed from Nov 3 as a low-priority extra; they are kept out of git and
are marked `visibility: internal`.

## 2. Scraping and cleaning

The scraper checks `robots.txt`, uses an honest User-Agent with a contact address, waits 3 seconds
between requests to the same site, caches raw pages, and logs a status for every URL. It never
works around robots.txt, paywalls, logins or bot challenges. Text is extracted with trafilatura
(keeping headings), cleaned heuristically, and must pass quality gates (for example at least 150
words). Details and output schema: `data_pipeline/scraper/README.md`.

Result: 356 of 412 URLs usable (category 1: 150, category 2: 105, category 10: 101). The 56 skipped:
20 blocked by robots.txt, 16 bot challenges, 7 HTTP errors, 6 too short, 3 redirected to a generic
page, 2 duplicates, 1 paywall, 1 PDF. `data/scrape/summary.md` lists them by domain.

## 3. Chunking

Pages are split by heading into sections, then split again by meaning inside each section using
LangChain's SemanticChunker with `all-MiniLM-L6-v2`. Each chunk keeps its original text, source
offsets, source URL, heading, category, and visibility/sensitivity labels, so every unit can be
traced back to the exact passage. Contract and settings: [chunking.md](chunking.md).

## 4. Extraction

Claude (`claude-sonnet-5-5`) reads one chunk at a time, together with its page title, heading and
source URL, and records units by calling a `record_knowledge_units` tool. The prompt
(`prompts/extraction_prompt.txt`, with `prompts/classification_prompt.txt` for category) tells
the model to act as a strict filter rather than a summarizer. For each candidate it must decide:

- **Level:** `common_sense` and `content` (dropped) or `know_how` and `knowledge` (kept), using
  four tests: is it obvious to a layperson, does it state a concrete mechanism (`actionable_step`),
  what is the context (who, industry, company size, situation), and is there a measured outcome.
- **Know-how** needs a non-obvious how-to and a specificity score of at least 3. **Knowledge**
  needs an explicit measured result stated in the chunk and a score of at least 4. A recommendation
  alone never counts as proof, so `outcome` stays null unless a result is reported.
- **Grounding:** no invented facts; unsupported context fields are `"unknown"`; the
  `evidence_quote` must be copied character for character from the chunk.
- One standalone, atomic `claim` per unit, with pronouns resolved from the heading and page title.

Code then adds the fields the model should not decide: ids, source URL and publisher, source tier
and authority weight, a canonical claim hash for deduplication, and `embed_text` (the text that
is embedded). The `embedding` field stays empty until the embed stage.

Model choice: we compared claude-sonnet-4-5 and claude-sonnet-5-5 and several prompt versions on
the same test pages. 5.5 was clearly better; later prompt versions gave smaller gains. The
extractor uses automatic tool choice because 5.5 rejects a forced tool call, and a system
instruction tells it to always answer through the tool.

## 5. Filtering and validation

The retention rule keeps only `know_how` and `knowledge` units (4,805 extracted, 4,343 kept). The
validator then rejects any unit that fails one of these checks:

1. It matches the JSON schemas in `schemas/` (required fields, types, `source_url` present).
2. Its level is one the client keeps.
3. Its `source_url` equals the one on its parent chunk.
4. Its `evidence_quote` is found verbatim in the parent chunk (after normalizing quotes, dashes and
   whitespace).

Result: 4,335 passed. Eight were rejected because the quote was not found in the chunk. 126 more
were first rejected for a missing section heading (stored as `None`); they were fixed by using an
empty heading and re-validated.

## 6. Deduplication

When several sources state the same claim in the same context (who, industry, company size,
situation), the deduplicator keeps one unit anchored on the highest-authority source and lists the
others as corroborating sources, raising `corroboration_count`. The same topic in a different
context (for example SMB versus enterprise) stays as separate units. Source tiers: Tier 1 > Tier 2
> Tier 3.

## 7. Embedding and storage

All units and all incoming questions are embedded with the same model, `all-MiniLM-L6-v2`
(384 dimensions, normalized), through the shared `embed/` module. The database column is
`vector(384)`, so changing the model needs a new migration and re-embedding every unit. Units are
loaded into Postgres by the uploader (upsert by id, never delete). The MCP server reads the
`served_units` view and embeds questions with an ONNX copy of the same weights.

## Known limitations

- **Claims are not checked against their quotes.** The validator proves the quote exists in the
  source, not that the claim is fully supported by it. In small early samples, some claims went
  beyond their quote. Spot-check before relying on a unit, and see the handoff notes in the README.
- **Citation is not proof.** Units record what a source says. Public sources are practitioner
  opinion, vendor content and research; a unit is not evidence that the practice works.
- **Source skew.** Category 1 is dominated by a few sites (one site supplies 75 of its 150 pages).
  Category 2 and 10 spread across many publishers, but each has few pages per publisher.
- **Gaps in coverage.** Pages blocked by robots.txt or bot protection, paywalled pages and PDFs are
  not included. Cleaning is heuristic and can leave some promotional text.
- **Internal documents** have not been extracted yet and have no source URL, which the schema
  currently requires.
- **Extractor edge cases** (missing heading stored as `None`; model sometimes returns the unit list
  as text) are listed in the README handoff notes.
- **Entity matching is weak.** Named methods are normalized (for example MEDDIC and MEDDICC match),
  but other spellings and aliases will be missed.
