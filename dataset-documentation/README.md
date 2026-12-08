# Dataset documentation

The [Fall 2026 dataset handoff](DATASETDOC-fa26.md) describes the Salesforce sales knowledge corpus, its three categories, and where to find the raw and cleaned data.

- [Source URL list](../data/urls/public_urls_compiled.txt) contains the 412 URLs selected for scraping.
- [Scrape report](../data/scrape/scrape_report.csv) records the outcome for each URL. Filter to `status=ok` for the 356 usable pages.
- [Data locations and access](DATASETDOC-fa26.md#where-the-data-lives) covers local and SCC storage, plus the Heroku retrieval store.

[DATASETDOC.md](DATASETDOC.md) is the blank Spark! template.
