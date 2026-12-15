# Sales Knowledge Extraction and MCP Retrieval System

BU Spark! DS 549 capstone (Fall 2026) for Salesforce. We turn public sales best-practice pages
(and a small set of internal Salesforce documents) into short, cited **knowledge units**, store
them in Postgres with pgvector, and serve them to Salesforce agents through an **MCP server** with
category-specific tools. Public recommendations are never described as proven seller outcomes: a
citation means "a source says this", not "this was shown to work".

## Project goals

- Give a Salesforce agent a trustworthy way to look up sales know-how and evidence, with every
  answer traceable to a source URL, publisher, date and an exact supporting quote.
- Keep only what the client defines as useful: **know-how** (a practical way to do something) and
  **knowledge** (evidence-backed experience). Drop common sense and generic content. Definitions:
  [docs/categories_and_terms.md](docs/categories_and_terms.md).
- Cover three categories: Sales Methodology and Process, Segmentation and Territory, and
  Enablement Operations.
- Make the pipeline repeatable, so new sources or categories can be added without a rewrite.

## What the project delivered (outputs)

| Output | Where |
|---|---|
| Live MCP server (9 tools, no login) | https://bu-research-7dc3f331235a.herokuapp.com/mcp (status page at `/`) |
| Connection guide for agents | [docs/mcp_setup.md](docs/mcp_setup.md), tool contracts in [docs/mcp_tool_map.md](docs/mcp_tool_map.md) |
| Knowledge store (Heroku Postgres + pgvector) | schema in `database/migrations/001_init.sql`; 356 documents, 6,004 chunks, 4,335 validated units loaded Nov 16 |
| Pipeline code: scrape, chunk, extract, validate, dedupe, embed, upload | `data_pipeline/`, one command in [Run the whole pipeline](#run-the-whole-pipeline) |
| Extraction methodology (how pages become units, what was checked, limits) | [docs/extraction_methodology.md](docs/extraction_methodology.md) |
| Deployment and redeploy steps | [deployment/heroku_notes.md](deployment/heroku_notes.md) |

Numbers for the public run: 412 source URLs, 356 scraped successfully, 6,004 chunks, 4,805 units
extracted, 4,343 kept as know-how or knowledge, 4,335 passed validation (see the methodology doc).
There is no dashboard; the demo is the live MCP endpoint and its status page.

## Repository structure

```text
├── README.md, CLAUDE.md          # this file; working rules and client decisions
├── requirements.txt              # pipeline dependencies
├── requirements-server.txt       # MCP server only (no PyTorch)
├── .env.example                  # variable names only; never commit real values
├── Dockerfile, heroku.yml        # MCP server image (Heroku)
│
├── data/
│   ├── urls/public_urls_compiled.txt   # source list (412 URLs, categories 1, 2, 10)
│   ├── scrape/                         # manifest and run reports (URLs and statuses only)
│   └── samples/                        # small public samples
│
├── data_pipeline/
│   ├── scraper/            # scraper package (see data_pipeline/scraper/README.md)
│   ├── scc/                # SCC batch jobs: run_pipeline.sh (whole pipeline), chunk.sh
│   ├── chunker.py          # semantic chunks
│   ├── extractor.py        # Claude extraction of knowledge units
│   ├── validator.py        # schema, retention and evidence checks
│   ├── deduplicator.py     # merge same claims across sources
│   ├── embedder.py         # vectors for each unit
│   ├── uploader.py         # load into Postgres
│   └── run_pipeline.py     # runs every stage in order
│
├── embed/                  # shared embedding interface (pipeline AND MCP server)
├── prompts/                # extraction and classification prompts
├── schemas/                # knowledge unit and metadata JSON schemas
├── database/               # migrations, migrate.py, queries.py, connection.py
├── mcp_server/             # server, tools, retrieval, filters, ranking, status page
├── tests/                  # unit tests (python3 -m pytest tests)
├── docs/                   # chunking, extraction methodology, categories and terms, MCP guides
└── deployment/             # heroku_notes.md (deploy, update, roll back)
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
[tool contracts and setup](docs/mcp_tool_map.md) for local Streamable HTTP usage,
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

## Deployment notes

The MCP server runs on the shared Heroku app `bu-research` (one Basic web dyno, about $7/month)
and reads the Heroku Postgres database attached to it. Heroku builds the `Dockerfile` when you
push a commit to the `heroku` remote; pushing to GitHub does not deploy.

```bash
heroku git:remote -a bu-research      # once
git push heroku HEAD:main             # redeploy the branch you are on (use dev)
heroku logs --tail -a bu-research     # watch startup
```

New or re-extracted units do not need a redeploy: run the uploader and the server reads the
database on every call. Full steps, config variables, health check, rollback and how to turn the
server off: [deployment/heroku_notes.md](deployment/heroku_notes.md). The dyno keeps billing until
it is scaled to zero (`heroku ps:scale web=0 -a bu-research`).

## Handoff notes for the next team

**What we did and what this repo contains**

- Scraped 356 of 412 public sources (robots.txt and terms respected; blocked pages are logged,
  never bypassed), cut them into 6,004 semantic chunks, and extracted 4,335 validated knowledge
  units with Claude (`claude-sonnet-5-5`).
- Built the Postgres/pgvector store and a live MCP server with nine tools. Embeddings use
  `all-MiniLM-L6-v2` (384 dimensions, normalized) in both the pipeline and the server.
- Wrote the docs the client asked for: methodology, tool map, setup guide, terms and categories.

**Next tasks (roughly in priority order)**

1. **Evaluate the MCP tools.** Agree with the client on example questions and what a good answer
   looks like, then check whether returned units actually support the agent's answers. Add the
   tools the client finds missing; the tool set is meant to grow from failed calls.
2. **Improve out-of-scope handling.** Tool descriptions and input validation should help agents
   decline questions the tools cannot answer (for example "How do I make pizza?").
3. **Check claim-versus-quote support.** The validator confirms every evidence quote appears
   verbatim in its chunk but does not check that the claim is fully supported by the quote.
   `prompts/validation_prompt.txt` (on the `Aaliyah` branch) is a starting point.
4. **Fix known extractor issues** in `data_pipeline/extractor.py`: a missing section heading is
   stored as `None` (the schema needs a string; use `chunk.get("heading") or ""`), and with
   `tool_choice: auto` the model sometimes returns its `units` list as one block of text, which
   must be parsed or the chunk retried. Both showed up in the full run and were worked around
   outside the repo.
5. **Extract the internal documents** (not done yet) and decide how internal units are
   identified, since they have no source URL (`internal://<doc_id>` or an optional `source_url`
   plus a required source path).
6. **Add sources, categories or an automated crawler** (stretch goal). New categories are new rows
   in the `categories` table; the category `description` column is still empty.
7. **Make the embedder support adding new units over time** without re-embedding everything.

**Where to start**

1. Read `CLAUDE.md` (client decisions, terms, working rules), then
   [docs/extraction_methodology.md](docs/extraction_methodology.md) and
   [docs/mcp_setup.md](docs/mcp_setup.md).
2. Connect to the live server (MCP Inspector or an agent) and try a few questions per category.
3. Run the tests: `python3 -m pytest tests`.
4. Dry-run the pipeline: `python3 -m data_pipeline.run_pipeline --dry-run`.
5. You will need: an `ANTHROPIC_API_KEY` for extraction (it costs money; a full public run is
   about an hour), access to the Heroku app `bu-research` for deploys and the database URL, and
   access to the team project space on SCC (`/projectnb/sparkgrp/`), where scraped text, chunks
   and run outputs live. Ask the PM/TPM for access.

**Cautions**

- Scraped text and internal documents are gitignored and must never be committed. Secrets belong in
  `.env` or environment variables only.
- The server has no login by client decision; do not send it confidential input.
- A full extraction run re-sends every chunk to the API. Use `--only-new` after adding links.
