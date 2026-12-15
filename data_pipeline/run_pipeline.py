"""Run the whole data pipeline, or a range of it, one stage after another.

Stages (in order):
  scrape    link file -> polite fetch -> clean docs + registry        (data_pipeline.scraper)
  internal  internal .txt files -> clean docs (only with --internal-dir)
  chunk     clean docs -> semantic chunks                             (data_pipeline.chunker)
  extract   chunks -> knowledge units, via Claude (needs ANTHROPIC_API_KEY; costs money)
  validate  units -> schema/quote/epistemic checks                    (data_pipeline.validator)
  dedupe    merge units that say the same thing in the same context   (data_pipeline.deduplicator)
  embed     units -> 384-dim MiniLM vectors                           (data_pipeline.embedder)
  upload    everything -> Postgres (DATABASE_URL). Runs ONLY with --upload, and only after a
            preflight: units file complete (ids, 384-dim embeddings), target host and counts shown,
            refused if the run has under 80% of the units already loaded for the SAME documents
            (new sources pass; --allow-shrink overrides),
            then an uploader --dry-run, then the real write.

Each stage is the same command you could run by hand; this script just chains them and keeps
every output of one run in one folder, so any stage can be inspected or re-run on its own.

Examples (from the repository root):
  python3 -m data_pipeline.run_pipeline --dry-run                    # print the commands only
  python3 -m data_pipeline.run_pipeline --categories 1,2,10          # scrape .. embed
  python3 -m data_pipeline.run_pipeline --only-new                   # added links: extract only new docs
  python3 -m data_pipeline.run_pipeline --from chunk --to validate --run-dir data/output/runs/2026-12-01
  python3 -m data_pipeline.run_pipeline --from upload --upload --run-dir data/output/runs/2026-12-01

Run folder layout (default data/output/runs/<today>/):
  chunks.json  units_all_levels.json  units.json  units_validated.json  units_rejected.json
  units_deduped.json  units_embedded.json  internal/ (if --internal-dir)
The scrape output (page cache, clean docs, registry) is shared across runs so re-runs are
resumable: --scrape-out, default $SCRAPER_OUT or data/output/scrape.
"""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from urllib.parse import urlparse

STAGES = ["scrape", "internal", "chunk", "extract", "validate", "dedupe", "embed", "upload"]
EMBED_DIM = 384           # all-MiniLM-L6-v2, fixed by migration 001
MIN_UNIT_RATIO = 0.8      # refuse an upload with < 80% of the units the DB holds for the same documents


def load_dotenv(path=Path(".env")):
    """Pass .env values (ANTHROPIC_API_KEY, SCRAPER_CONTACT, ...) to the stages; real env wins."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def py(module, *args):
    return [sys.executable, "-u", "-m", module, *[str(a) for a in args]]


def check_units_file(path):
    """Return a list of problems with the embedded-units file (empty list = looks fine)."""
    path = Path(path)
    if not path.exists():
        return [f"{path} does not exist (did the embed stage run?)"]
    units = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(units, list) or not units:
        return [f"{path} has no units"]
    problems = []
    ids = [u.get("unit_id") for u in units]
    if None in ids:
        problems.append(f"{ids.count(None)} units have no unit_id")
    dupes = len(ids) - len(set(ids))
    if dupes:
        problems.append(f"{dupes} duplicate unit_ids")
    bad = sum(not isinstance(u.get("embedding"), list) or len(u["embedding"]) != EMBED_DIM for u in units)
    if bad:
        problems.append(f"{bad} of {len(units)} units lack a {EMBED_DIM}-dim embedding")
    return problems


def run_doc_ids(chunks_path):
    """Documents that went through this run (from its chunks file), whether or not they yielded units."""
    path = Path(chunks_path)
    if not path.exists():
        return set()
    return {c["doc_id"] for c in json.loads(path.read_text(encoding="utf-8")) if c.get("doc_id")}


def database_counts(doc_ids):
    """Read-only: (host name, units in the DB overall, units in the DB for these documents).

    The URL itself is never printed.
    """
    from database.connection import connect, database_url

    host = urlparse(database_url()).hostname
    with connect() as conn:
        total = conn.execute("select count(*) from units").fetchone()[0]
        same = conn.execute("select count(*) from units u join chunks c using (chunk_id) "
                            "where c.doc_id = any(%s)", (sorted(doc_ids),)).fetchone()[0]
    return host, total, same


def database_doc_ids(doc_ids):
    """Read-only: which of these documents already have chunks in the database."""
    from database.connection import connect

    with connect() as conn:
        rows = conn.execute("select distinct doc_id from chunks where doc_id = any(%s)",
                            (sorted(doc_ids),)).fetchall()
    return {r[0] for r in rows}


def keep_new_chunks(chunks_path):
    """--only-new: keep only chunks of documents the database doesn't have yet.

    The full chunker output is kept beside it as chunks_all.json. Returns the number of new
    documents (0 means there is nothing to extract).
    """
    path = Path(chunks_path)
    chunks = json.loads(path.read_text(encoding="utf-8"))
    docs = {c["doc_id"] for c in chunks}
    known = database_doc_ids(docs)
    kept = [c for c in chunks if c["doc_id"] not in known]
    path.with_name("chunks_all.json").write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
    path.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
    new_docs = len(docs - known)
    print(f"\n=== only-new: {len(docs)} documents chunked, {len(known)} already in the database, "
          f"{new_docs} new -> keeping {len(kept)} of {len(chunks)} chunks (all chunks: {path.with_name('chunks_all.json')})",
          flush=True)
    return new_docs


def preflight_upload(units_path, chunks_path, allow_shrink=False):
    """Sanity checks before writing to the database. Returns True if the upload may go ahead.

    The shrink check compares this run with what the database already holds for the SAME
    documents, so a run over only a few new sources is not mistaken for a broken full run.
    """
    print("\n=== upload preflight", flush=True)
    problems = check_units_file(units_path)
    new = len(json.loads(Path(units_path).read_text(encoding="utf-8"))) if Path(units_path).exists() else 0
    docs = run_doc_ids(chunks_path)
    if not docs:
        problems.append(f"{chunks_path} is missing or has no documents")
    host, total, same = database_counts(docs)
    print(f"Target database host: {host}\nUnits in database (all sources): {total}\n"
          f"Documents in this run: {len(docs)}\n"
          f"Units in database for these documents: {same}\nUnits in this run: {new}")
    if same and new < MIN_UNIT_RATIO * same and not allow_shrink:
        problems.append(f"this run has {new} units for its {len(docs)} documents, under {MIN_UNIT_RATIO:.0%} "
                        f"of the {same} already loaded for them (a partial or broken run?). "
                        "Re-run with --allow-shrink if this is intended")
    for p in problems:
        print(f"  REFUSED: {p}", file=sys.stderr)
    if not problems:
        print("Preflight passed. Upload adds/overwrites by id; it never deletes rows.")
    return not problems


def build_steps(args):
    """Return [(stage, [command, ...]), ...] for the selected range."""
    run, scrape = Path(args.run_dir), Path(args.scrape_out)
    internal = run / "internal"
    f = {name: run / name for name in ("chunks.json", "units.json", "units_all_levels.json",
                                       "units_validated.json", "units_rejected.json",
                                       "units_deduped.json", "units_embedded.json")}
    docs = [scrape / "clean"] + ([internal / "clean"] if args.internal_dir else [])

    upload = py("data_pipeline.uploader", "--registry", scrape / "registry.jsonl",
                "--docs", *docs, "--chunks", f["chunks.json"], "--units", f["units_embedded.json"])
    scrape_run = py("data_pipeline.scraper", "run") + (["--category", args.categories] if args.categories else [])
    steps = {
        "scrape": [py("data_pipeline.scraper", "parse"), scrape_run, py("data_pipeline.scraper", "report")],
        "internal": [py("data_pipeline.scraper", "ingest-internal", "--dir", args.internal_dir, "--out", internal)]
        if args.internal_dir else [],
        "chunk": [py("data_pipeline.chunker", *[a for d in docs for a in ("--input", d)],
                     "--output", f["chunks.json"], "--threshold", 90, "--min-chunk-chars", 200,
                     "--max-chunk-chars", 2000, "--device", "cpu")],
        "extract": [py("data_pipeline.extractor", f["chunks.json"], f["units.json"],
                       "--all-levels-out", f["units_all_levels.json"])],
        "validate": [py("data_pipeline.validator", f["units.json"], f["chunks.json"],
                        f["units_validated.json"], "--rejected-out", f["units_rejected.json"])],
        "dedupe": [py("data_pipeline.deduplicator", f["units_validated.json"], f["units_deduped.json"])],
        "embed": [py("data_pipeline.embedder", f["units_deduped.json"], f["units_embedded.json"])],
        # Dry run first (prints what would load), then the real write.
        "upload": [upload + ["--dry-run"], upload],
    }
    first, last = STAGES.index(args.start), STAGES.index(args.stop)
    return [(s, steps[s]) for s in STAGES[first:last + 1] if steps[s]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-dir", default=f"data/output/runs/{date.today().isoformat()}",
                        help="folder for this run's outputs (default data/output/runs/<today>)")
    parser.add_argument("--scrape-out", default=None,
                        help="scrape output/cache folder (default $SCRAPER_OUT or data/output/scrape)")
    parser.add_argument("--categories", help="scrape only these categories, e.g. 1,2,10 (default all)")
    parser.add_argument("--internal-dir", help="folder of internal .txt files to ingest (never inside git)")
    parser.add_argument("--from", dest="start", choices=STAGES, default="scrape")
    parser.add_argument("--to", dest="stop", choices=STAGES, default=None,
                        help="last stage (default embed, or upload when --upload is given)")
    parser.add_argument("--upload", action="store_true", help="allow the upload stage (writes to DATABASE_URL)")
    parser.add_argument("--allow-shrink", action="store_true",
                        help=f"upload even if the run has under {MIN_UNIT_RATIO:.0%} of the units already loaded "
                             "for the same documents")
    parser.add_argument("--only-new", action="store_true",
                        help="after chunking, keep only documents the database doesn't have yet, so extraction "
                             "(and its cost) covers just new sources. Changed pages are NOT re-extracted.")
    parser.add_argument("--dry-run", action="store_true", help="print the commands without running them")
    args = parser.parse_args(argv)

    load_dotenv()
    args.scrape_out = args.scrape_out or os.environ.get("SCRAPER_OUT", "data/output/scrape")
    args.stop = args.stop or ("upload" if args.upload else "embed")
    if STAGES.index(args.start) > STAGES.index(args.stop):
        parser.error(f"--from {args.start} comes after --to {args.stop}")
    if args.stop == "upload" and not args.upload:
        parser.error("the upload stage writes to the database; add --upload to confirm")

    env = dict(os.environ, SCRAPER_OUT=str(args.scrape_out))
    steps = build_steps(args)
    if not args.dry_run:
        Path(args.run_dir).mkdir(parents=True, exist_ok=True)
    print(f"Run folder: {args.run_dir}\nScrape folder: {args.scrape_out}\n"
          f"Stages: {', '.join(s for s, _ in steps)}", flush=True)
    for stage, commands in steps:
        if stage == "upload" and not args.dry_run:
            run = Path(args.run_dir)
            if not preflight_upload(run / "units_embedded.json", run / "chunks.json", args.allow_shrink):
                print("\nUpload refused; the database was not changed.", file=sys.stderr)
                return 1
        for cmd in commands:
            shown = shlex.join(["python3"] + cmd[1:])
            print(f"\n=== {stage}: {shown}", flush=True)
            if args.dry_run:
                continue
            code = subprocess.run(cmd, env=env).returncode
            if code != 0:
                print(f"\nStage '{stage}' failed (exit {code}). Fix it, then resume with --from {stage} "
                      f"--run-dir {args.run_dir}", file=sys.stderr)
                return code
        if stage == "chunk" and args.only_new:
            if args.dry_run:
                print("\n=== only-new: keep chunks only from documents not yet in the database", flush=True)
            elif keep_new_chunks(Path(args.run_dir) / "chunks.json") == 0:
                print("\nNo new documents since the last upload; nothing to extract. Stopping.")
                return 0
    print("\nDone." if not args.dry_run else "\n(dry run: nothing was executed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
