"""Offline tests for the whole-pipeline runner: stage ranges, upload guard, preflight checks."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from data_pipeline import run_pipeline as rp


def unit(i, dim=384):
    return {"unit_id": f"u{i}", "embedding": [0.0] * dim}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_units(self, units):
        path = self.dir / "units_embedded.json"
        path.write_text(json.dumps(units))
        return path

    def write_chunks(self, doc_ids=("d1",)):
        path = self.dir / "chunks.json"
        path.write_text(json.dumps([{"chunk_id": f"c-{d}", "doc_id": d} for d in doc_ids]))
        return path

    def test_default_range_stops_before_upload_and_skips_internal(self):
        with patch("subprocess.run") as run:
            self.assertEqual(rp.main(["--dry-run", "--run-dir", str(self.dir)]), 0)
        run.assert_not_called()
        args = rp.argparse.Namespace(run_dir=self.dir, scrape_out="s", categories=None, internal_dir=None,
                                     start="scrape", stop="embed")
        self.assertEqual([s for s, _ in rp.build_steps(args)],
                         ["scrape", "chunk", "extract", "validate", "dedupe", "embed"])

    def test_upload_requires_flag(self):
        with self.assertRaises(SystemExit):
            rp.main(["--from", "upload", "--to", "upload", "--dry-run"])

    def test_upload_stage_runs_uploader_dry_run_first(self):
        args = rp.argparse.Namespace(run_dir=self.dir, scrape_out="s", categories=None, internal_dir=None,
                                     start="upload", stop="upload")
        (_, commands), = rp.build_steps(args)
        self.assertEqual(commands[0][-1], "--dry-run")
        self.assertNotIn("--dry-run", commands[1])

    def test_units_file_checks(self):
        self.assertIn("does not exist", rp.check_units_file(self.dir / "missing.json")[0])
        self.assertEqual(rp.check_units_file(self.write_units([unit(1), unit(2)])), [])
        problems = rp.check_units_file(self.write_units([unit(1), unit(1), unit(2, dim=10), {"embedding": None}]))
        text = " ".join(problems)
        self.assertIn("no unit_id", text)
        self.assertIn("duplicate", text)
        self.assertIn("2 of 4 units lack", text)

    def test_preflight_refuses_shrinking_run_unless_allowed(self):
        path, chunks = self.write_units([unit(i) for i in range(70)]), self.write_chunks()
        # DB holds 100 units for this run's documents: 70 is a shrink.
        with patch.object(rp, "database_counts", return_value=("db.example", 5000, 100)):
            self.assertFalse(rp.preflight_upload(path, chunks))
            self.assertTrue(rp.preflight_upload(path, chunks, allow_shrink=True))
        with patch.object(rp, "database_counts", return_value=("db.example", 5000, 80)):
            self.assertTrue(rp.preflight_upload(path, chunks))

    def test_run_over_only_new_sources_passes(self):
        path, chunks = self.write_units([unit(1), unit(2)]), self.write_chunks(["new1", "new2"])
        with patch.object(rp, "database_counts", return_value=("db.example", 4335, 0)) as counts:
            self.assertTrue(rp.preflight_upload(path, chunks))
        counts.assert_called_once_with({"new1", "new2"})

    def test_preflight_needs_chunks_file(self):
        with patch.object(rp, "database_counts", return_value=("db.example", 0, 0)):
            self.assertFalse(rp.preflight_upload(self.write_units([unit(1)]), self.dir / "none.json"))

    def test_only_new_keeps_unseen_documents(self):
        path = self.dir / "chunks.json"
        path.write_text(json.dumps([{"chunk_id": "a1", "doc_id": "old"}, {"chunk_id": "b1", "doc_id": "new"},
                                    {"chunk_id": "b2", "doc_id": "new"}]))
        with patch.object(rp, "database_doc_ids", return_value={"old"}):
            self.assertEqual(rp.keep_new_chunks(path), 1)
        self.assertEqual([c["chunk_id"] for c in json.loads(path.read_text())], ["b1", "b2"])
        self.assertEqual(len(json.loads((self.dir / "chunks_all.json").read_text())), 3)

    def test_only_new_stops_before_extract_when_nothing_new(self):
        calls = []

        def fake_run(cmd, env):
            calls.append(cmd[3])
            if cmd[3] == "data_pipeline.chunker":
                (self.dir / "chunks.json").write_text(json.dumps([{"chunk_id": "a1", "doc_id": "old"}]))
            return rp.subprocess.CompletedProcess(cmd, 0)
        with patch.object(rp, "database_doc_ids", return_value={"old"}), patch("subprocess.run", fake_run):
            code = rp.main(["--from", "chunk", "--only-new", "--run-dir", str(self.dir)])
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["data_pipeline.chunker"])

    def test_refused_preflight_never_runs_uploader(self):
        self.write_units([unit(1)])
        self.write_chunks()
        with patch.object(rp, "database_counts", return_value=("db.example", 100, 100)), \
                patch("subprocess.run") as run:
            code = rp.main(["--from", "upload", "--upload", "--run-dir", str(self.dir)])
        self.assertEqual(code, 1)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
