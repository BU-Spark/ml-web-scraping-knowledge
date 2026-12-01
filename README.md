# Sales Knowledge Extraction and MCP Retrieval System

BU DS 549 capstone for Salesforce. The current direction is a public sales
best-practice and know-how retrieval system, pending sponsor confirmation.
Public recommendations must not be described as proven seller outcomes.

## Repository structure

```text
sales-knowledge-project/
│
├── README.md
├── requirements.txt
├── .env.example
│
├── data_pipeline/
│   ├── scraper/            # scraper package (see data_pipeline/scraper/README.md)
│   ├── scc/                # SCC batch jobs: run_pipeline.sh (whole pipeline), chunk.sh
│   ├── chunker.py
│   ├── extractor.py
│   ├── validator.py
│   ├── deduplicator.py
│   ├── embedder.py
│   ├── uploader.py
│   └── run_pipeline.py     # runs every stage in order (see below)
│
├── embed/                  # shared embedding interface (pipeline AND MCP server)
│   ├── __init__.py
│   └── model.py
│
├── prompts/
│   ├── extraction_prompt.txt
│   └── classification_prompt.txt
│
├── schemas/
│   ├── knowledge_unit_schema.json
│   └── metadata_schema.json
│
├── database/
│   ├── migrations/001_init.sql
│   ├── migrate.py
│   ├── queries.py
│   └── connection.py
│
├── mcp_server/
│   ├── server.py
│   ├── tools.py
│   ├── retrieval.py
│   ├── filters.py
│   ├── ranking.py
│   └── landing.py          # status page at /
│
├── tests/
│   ├── test_extraction.py
│   ├── test_database.py
│   └── test_mcp_tools.py
│
├── docs/                   # extraction methodology, MCP tool schema (outlines)
│
├── Dockerfile, heroku.yml  # MCP server image (Heroku)
│
└── deployment/
    └── heroku_notes.md
```

## Setup and implemented commands

Run from the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
echo "SCRAPER_CONTACT=<team email>" >> .env        # goes in the scraper's User-Agent
python3 -m data_pipeline.scraper parse                 # link file -> manifest
python3 -m data_pipeline.scraper run --category 1,2    # scrape (resumable)
python3 -m data_pipeline.chunker --input data/output/scrape/clean --threshold 90
python3 -m pytest tests
```

## Run the whole pipeline

`data_pipeline/run_pipeline.py` chains every stage: scrape -> (internal ingest) -> chunk ->
extract -> validate -> dedupe -> embed -> upload. Each stage is the same command you could
run by hand; the runner only passes file paths along and keeps one run's outputs together in
`data/output/runs/<date>/`. Extraction calls Claude (`ANTHROPIC_API_KEY` in `.env`) and costs
money. Upload writes to `DATABASE_URL` and only runs with `--upload`, after a preflight: it
shows the target host and unit counts, checks every unit has an id and a 384-dim embedding,
refuses a run with under 80% of the units already loaded *for the same documents* (new sources
always pass; `--allow-shrink` overrides), then
prints an uploader dry run before writing. Upload adds/overwrites by id; it never deletes.

Scraping skips URLs already scraped, but chunking covers every page, so without `--only-new`
extraction re-runs on all chunks (as costly as a full run). `--only-new` keeps only chunks from
documents not yet in the database (full chunker output saved as `chunks_all.json`). Pages whose
content changed are not re-extracted in that mode; do a full run for that.

```bash
python3 -m data_pipeline.run_pipeline --dry-run                    # show the commands
python3 -m data_pipeline.run_pipeline --categories 1,2,10          # scrape .. embed
python3 -m data_pipeline.run_pipeline --only-new                   # after adding links: only new docs
python3 -m data_pipeline.run_pipeline --from extract --run-dir data/output/runs/2026-12-01  # resume
python3 -m data_pipeline.run_pipeline --from upload --upload --run-dir data/output/runs/2026-12-01
qsub -P sparkgrp data_pipeline/scc/run_pipeline.sh                  # same, on SCC (project space)
```

The scraper writes one clean JSON doc per page to `data/output/scrape/clean/` plus a source
registry. The semantic chunker reads clean documents directly and writes
`data/output/chunking/chunks_semantic.json` plus a summary. The Oct demo chunkers
(character vs semantic comparison) were removed; they are kept at git tag `oct8-demo`.

Semantic chunking requires the listed LangChain/sentence-transformers dependencies
and downloads its embedding model on first use.

The scraper checks robots.txt with Protego (an unreadable robots.txt counts as blocked),
uses an honest User-Agent with a contact address, waits 3 s between requests to the same
site, caches raw pages, and records a status for every URL (`ok`, `blocked_robots`,
`bot_challenge`, `too_short`, ...). It never works around blocks, paywalls or logins.
Cleaning is heuristic and may leave some promotional content. Full details, output schema
and statuses: `data_pipeline/scraper/README.md`. The Oct 8 demo scraper is at tag `oct8-demo`.

## Architecture and knowledge requirements

SCC batch processing: URLs → scrape → clean → semantic chunks → LLM extraction →
validation/classification/deduplication → embeddings → upload to Heroku Postgres.
Heroku hosts Postgres with pgvector and an authenticated MCP retrieval service.
Salesforce agents query Heroku; they do not need access to SCC.

The three categories are Sales Methodology and Process, Segmentation and Territory,
and Enablement Operations. The source list is `data/urls/public_urls_compiled.txt`
(412 URLs); run reports are in `data/scrape/` (`summary.md`, `scrape_report.csv`).

Knowledge units should be independent, actionable, and traceable to supporting
passages and source URLs. Capture context only when supported; leave unknown values
empty or null. Distinguish practitioner guidance, procedures, research, and case
evidence. A source recommending an action does not establish its effectiveness.
The supplied example knowledge-unit schema and proposed MCP tool names are not yet
final contracts. Preserve source/chunk references for audits and reruns.

Use compatible embedding models for stored knowledge units and incoming queries.
Confirm SCC network requirements, API authorization, database/vector support, and
MCP authentication before implementing those integrations. Internal Salesforce documents
(markdown .txt) are allowed as of Nov 3: ingest them with
`python3 -m data_pipeline.scraper ingest-internal`, keep them in gitignored `data/internal/`
or team-only SCC space, and never commit them. Output docs are marked `visibility: internal`.

## Configuration and collaboration

Secrets belong in approved environment variables or secret management; `.env.example`
contains names only. The scraper loads `.env`; the chunker reads exported environment variables or CLI flags. Never commit
credentials or internal Salesforce data. Heroku hosting does not itself establish
authentication or authorization.

Work on personal or feature branches based on `dev`. Changes
may be pushed/integrated directly into `dev`; a PR is required from `dev` to `main`.
Do not force-push or include AI co-author lines. The Oct 8 demo remains available at
`oct8-demo`. Keep prompts separate from code and add implementations incrementally.

## MCP retrieval tools

Nine MCP tools are implemented against the Postgres `served_units` view. See
[tool contracts and setup](docs/mcp_tool_schema.md) for local Streamable HTTP usage,
examples, filters, schema details, and analysis/scoring limitations. Run
`python3 -m mcp_server.server` after installing requirements and configuring the
existing store's `DATABASE_URL`. This does not apply migrations or deploy the app.
Per the latest client decision in `CLAUDE.md`, public and internal units are served
without login, with labels retained; deployment policy can narrow serving to public.
This supersedes older authentication-pending notes above.

## Semantic chunking

See [docs/chunking.md](docs/chunking.md) for the record contract, tags, CLI,
privacy labels, model settings, and current limitations. Chunks preserve the source
text and metadata; they are inputs to extraction, not extracted knowledge units.
