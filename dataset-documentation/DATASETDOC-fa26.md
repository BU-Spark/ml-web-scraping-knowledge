# Salesforce sales knowledge dataset

## Project Information

- **What is the project name?**
  - Sales Knowledge Extraction and MCP Retrieval System.
- **What is the link to the project’s GitHub repository?**
  - [BU Spark! project repository](https://github.com/BU-Spark/ml-web-scraping-knowledge)
- **What is the link to the Spark!-owned project Drive folder?**
  - The repository does not record the Drive link. Ask the PM/TPM for the link and access.
- **What is the project about, and what is its goal?**
  - The project turns public sales guidance into short, cited records that Salesforce agents can retrieve through MCP. See the [project README](../README.md).
- **Who is the client, and who are the client contacts?**
  - Salesforce. Brian Floyd was the day-to-day contact, and Shawn Waterman was the Director of Product Management. See the [project notes](../CLAUDE.md).
- **What class was this project part of?**
  - BU Spark! DS 549, Fall 2026.

## Dataset Information

- **What datasets did the project use?**
  - The main dataset is a corpus of public sales guidance. The [compiled source list](../data/urls/public_urls_compiled.txt) contains the 412 URLs selected for scraping. The [parsed manifest](../data/scrape/manifest.jsonl) records each URL and its category. The [scrape report](../data/scrape/scrape_report.csv) records each outcome. Filter to `status=ok` for the 356 usable pages. Salesforce also supplied internal documents for a separate ingestion path. The public run excludes those documents.
- **Where is the data dictionary?**
  - See the [data dictionary](#data-dictionary) for record formats, key fields, and links to the schemas.
- **What keywords describe the dataset?**
  - Natural language processing, information extraction, semantic retrieval, sales methodology, territory segmentation, and sales enablement.

### Where the data lives

| Artifact | Location |
| --- | --- |
| Tracked inputs and reports | [URL list](../data/urls/public_urls_compiled.txt), [manifest](../data/scrape/manifest.jsonl), [scrape report](../data/scrape/scrape_report.csv), and [scrape summary](../data/scrape/summary.md). |
| Raw scrape cache | `$SCRAPER_OUT/raw/`, with fetched HTML and response headers. |
| Cleaned public text | `$SCRAPER_OUT/clean/<doc_id>.json`, one JSON document per usable page. |
| Source registry | `$SCRAPER_OUT/registry.jsonl`, the scraper's record of outcomes and output paths. |
| Pipeline run artifacts | `data/output/runs/<date>/` locally or `/projectnb/sparkgrp/ml-salesforce-webscraping-mcp/DATA/output/runs/<date>/` by default on SCC. The run folder holds chunks and intermediate knowledge-unit files. |
| Served knowledge units | Heroku Postgres for the `bu-research` app. Use the [MCP connection guide](../docs/mcp_setup.md) for retrieval or ask the PM/TPM for database access. |
| Salesforce-supplied internal documents | Team-only SCC storage or gitignored `data/internal/` locally. The ingest command writes to a separate `$INTERNAL_OUT` directory. The public-run counts exclude these documents. |

`SCRAPER_OUT` defaults to `data/output/scrape/` locally and `/projectnb/sparkgrp/ml-salesforce-webscraping-mcp/DATA/output/scrape/` in the [SCC batch script](../data_pipeline/scc/run_pipeline.sh). Check the job's `DATA`, `RUN_DIR`, and `SCRAPER_OUT` settings if it used custom paths. The raw and cleaned scrape outputs stay in gitignored storage. The SCC paths above are script defaults. The exact directory of the November run has not been verified here.

### Motivation

- **Why was the dataset created?**
  - Salesforce agents needed a searchable collection of practical sales guidance with citations to the original passages. The corpus supports questions across three sales categories.

### Composition

- **What do the records represent, and what format do they use?**
  - A manifest or report row represents one source URL. A cleaned JSON document represents one usable web page. Chunks are passages from those documents. Knowledge units contain one extracted claim with an evidence quote, category, and source references. The [data dictionary](#data-dictionary) describes each record.
- **How many records are there?**
  - The public scrape attempted 412 URLs and produced 356 usable documents. The project notes report 6,004 chunks and 4,335 validated units for the November 16 public load.

| Public dataset snapshot | Count |
| --- | ---: |
| Attempted URLs | 412 |
| Usable cleaned documents | 356 |
| Semantic chunks | 6,004 |
| Validated knowledge units reported for the November 16 load | 4,335 |
| Primary category labels | 3 |

#### Data categories

| ID | Category | Description | Attempted | Usable |
| --- | --- | --- | ---: | ---: |
| 1 | Sales Methodology and Process | How sellers run deals, including discovery, qualification, deal stages, and methods such as MEDDICC. | 155 | 150 |
| 2 | Segmentation and Territory | How teams group accounts and assign territories, including SMB, commercial and enterprise segments, ideal customer profiles, and account tiers. | 130 | 105 |
| 10 | Enablement Operations | How teams onboard, train, and coach sellers and help them ramp up. | 127 | 101 |
| | **Total** | | **412** | **356** |

These counts use the primary category in the checked-in scrape report. Postgres stores category names. See [categories and key terms](../docs/categories_and_terms.md).

- **How representative is the collection?**
  - It is a curated collection of public sales sources. Publisher coverage is uneven, and scrape failures exclude some pages. The team did not validate representativeness across all sales guidance.
- **What information can be missing?**
  - Author names, publication dates, and business context depend on what the source provides. Some URLs have a scrape outcome and no cleaned document.
- **Are there recommended data splits?**
  - The corpus supports retrieval and has no prescribed training, validation, or test splits.
- **What are the main sources of noise or redundancy?**
  - Heuristic cleaning can leave promotional text. Publishers can repeat similar guidance, and extracted claims can go beyond what their quotes support. See the [extraction methodology](../docs/extraction_methodology.md).
- **What external resources and restrictions apply?**
  - The corpus depends on third-party web pages that can change or disappear. The raw cache preserves fetched copies where available. Check site-specific terms before reuse or redistribution. The [scrape summary](../data/scrape/summary.md) lists domains still awaiting terms review.
- **Does the dataset contain restricted information or identify individuals?**
  - Public pages can name authors or people discussed in the source. Salesforce-supplied internal files stay in approved team storage and are separate from the public corpus.

#### Data dictionary

| Record | Format | Key fields and reference |
| --- | --- | --- |
| URL manifest | JSON Lines | `url` and `url_normalized` identify the source. `doc_id` joins the manifest to the scrape report and cleaned file. `category` is the primary label and `also_categories` lists secondary labels. |
| Scrape report | CSV | `status` and `reason` explain the fetch outcome. `final_url` records the destination, `retrieved_at` records when it was retrieved, and `clean_path` points to usable output when available. |
| Clean document | JSON | Contains source metadata, text, and heading-based sections. See the [scraper guide](../data_pipeline/scraper/README.md#clean-doc-fields) for the field list and statuses. |
| Chunk | JSON | Contains section text, source identifiers, headings, character offsets, and access labels. See the [chunk record contract](../docs/chunking.md#record-contents). |
| Knowledge unit | JSON and Postgres | Contains an atomic claim, evidence quote, context, source references, and an embedding after processing. See the [unit schema](../schemas/knowledge_unit_schema.json) and [database schema](../database/migrations/001_init.sql). |

### Collection Process

- **How was the data collected and checked?**
  - The scraper fetched the curated URL list, checked robots.txt and configured domain rules, and logged each outcome. Quality checks screened for failures, short pages, and duplicate content. See the [scrape report](../data/scrape/scrape_report.csv).
- **How were sources selected, and when were they collected?**
  - The client supplied a curated list across the three categories. The November 3, 2026 scrape attempted every URL in the manifest. The crawl date records when the team fetched a page. Publication dates vary by source and can be absent.

### Preprocessing, Cleaning, and Labeling

- **How was the data processed?**
  - The scraper extracts text and preserves headings. The pipeline splits documents into sections and semantic chunks, extracts and validates knowledge units, deduplicates claims, and computes embeddings. See the [extraction methodology](../docs/extraction_methodology.md).
- **Where are the raw and processed files?**
  - The scraper saves fetched HTML and headers in `$SCRAPER_OUT/raw/` and usable cleaned JSON in `$SCRAPER_OUT/clean/`. See [where the data lives](#where-the-data-lives) for the SCC and local paths.
- **Where is the processing code?**
  - See the [scraper implementation](../data_pipeline/scraper/) and [pipeline runner](../data_pipeline/run_pipeline.py).

### Uses

- **How has the dataset been used, and what could the next team use it for?**
  - It powers MCP retrieval of cited sales guidance. The next team can use it to evaluate retrieval quality and identify gaps in category or publisher coverage.
- **What limits future use?**
  - Uneven coverage and changing sources affect which guidance is available. A citation records what the source says. Claims about seller outcomes require supporting evidence beyond a citation alone.

### Distribution

- **Who can access the dataset?**
  - The repository holds the URL inventory and reports. The hosted MCP service exposes the public knowledge units. Raw and cleaned full-text artifacts stay in approved project storage, and internal documents stay in team-only storage. Ask the PM/TPM for SCC or database access and check publisher terms before redistributing source text.

### Maintenance

- **How can the next team extend the dataset?**
  - Add public sources to the compiled URL list under the appropriate category. Follow the [scraper guide](../data_pipeline/scraper/README.md) to parse the manifest, collect and review scrape results, and refresh reports. Use the [pipeline run instructions](../README.md#run-the-whole-pipeline) to process new documents and preserve source references and access labels.
