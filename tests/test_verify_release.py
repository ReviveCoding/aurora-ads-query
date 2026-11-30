from contextlib import contextmanager
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import verify_release as verify


class ReplayTests(unittest.TestCase):
    def test_interrupted_receipt_write_retains_partial_sibling_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            final = Path(tmp) / "verified.json"
            original = verify.tempfile.NamedTemporaryFile

            @contextmanager
            def interrupted_file(*args, **kwargs):
                with original(*args, **kwargs) as stream:
                    def interrupted_write(text):
                        stream.write(text[:12])
                        stream.flush()
                        raise KeyboardInterrupt("interrupted receipt write")
                    proxy = Mock(name=stream.name)
                    proxy.name = stream.name
                    proxy.write.side_effect = interrupted_write
                    yield proxy

            with patch.object(verify.tempfile, "NamedTemporaryFile", interrupted_file):
                with self.assertRaises(KeyboardInterrupt):
                    verify.publish_receipt(final, {"status": "pass"})
            self.assertFalse(final.exists())
            partial, = final.parent.glob(".verified-*.tmp")
            partial_bytes = partial.read_bytes()
            self.assertEqual(partial_bytes, b'{\n  "status"')
            verify.publish_receipt(final, {"status": "pass"})
            self.assertEqual(json.loads(final.read_text()), {"status": "pass"})
            self.assertEqual(partial.read_bytes(), partial_bytes)

    def test_receipt_publication_never_replaces_concurrent_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            final = Path(tmp) / "verified.json"
            link = verify.os.link

            def race(source, destination):
                self.assertEqual(json.loads(source.read_text()), {"status": "pass"})
                destination.write_text("concurrent evidence")
                link(source, destination)

            with patch.object(verify.os, "link", side_effect=race):
                with self.assertRaises(FileExistsError):
                    verify.publish_receipt(final, {"status": "pass"})
            self.assertEqual(final.read_text(), "concurrent evidence")
            temporary, = final.parent.glob(".verified-*.tmp")
            self.assertEqual(json.loads(temporary.read_text()), {"status": "pass"})

    def test_receipt_flush_failure_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            final = Path(tmp) / "verified.json"
            with patch.object(verify.os, "fsync", side_effect=OSError("flush failed")):
                with self.assertRaisesRegex(OSError, "flush failed"):
                    verify.publish_receipt(final, {"status": "pass"})
            self.assertFalse(final.exists())
            temporary, = final.parent.glob(".verified-*.tmp")
            self.assertEqual(json.loads(temporary.read_text()), {"status": "pass"})

    def test_interrupted_publication_resumes_without_replaying_stages(self):
        with self.completed_run() as (out, receipt, runner):
            receipt.unlink()  # Remove only this test's synthetic completed receipt.
            runner.reset_mock()
            with patch.object(verify.os, "link", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    verify.replay(1, out)
            self.assertFalse(receipt.exists())
            temporary, = out.glob(".verified-*.tmp")
            evidence = temporary.read_bytes()
            verify.replay(1, out)
            original = receipt.read_bytes()
            verify.replay(1, out)
            runner.assert_not_called()
            self.assertEqual(temporary.read_bytes(), evidence)
            self.assertEqual(receipt.read_bytes(), original)

    def test_malformed_completed_receipt_is_preserved(self):
        with self.completed_run() as (out, receipt, runner):
            for malformed in (b'{"status":', b'not JSON', b'\xff', b'[]',
                              b'{"status":"pass","status":"pass"}'):
                with self.subTest(receipt=malformed):
                    receipt.write_bytes(malformed)
                    runner.reset_mock()
                    with self.assertRaisesRegex(ValueError, "Invalid completed receipt"):
                        verify.replay(1, out)
                    runner.assert_not_called()
                    self.assertEqual(receipt.read_bytes(), malformed)

    def test_second_resume_cannot_change_an_active_run(self):
        import fcntl
        import os
        with self.completed_run() as (out, receipt, runner):
            fd = os.open(out, os.O_DIRECTORY)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                before = receipt.read_bytes()
                runner.reset_mock()
                with self.assertRaises(BlockingIOError):
                    verify.replay(1, out)
                self.assertEqual(receipt.read_bytes(), before)
                runner.assert_not_called()
            finally:
                os.close(fd)

    def test_unfinished_run_preserves_partial_copy_and_retries_only_its_stage(self):
        with self.completed_run() as (out, receipt, runner):
            receipt.unlink()
            folder = out / "baseline/initial"
            (folder / "generated/file-0").unlink()
            (out / "initial.log").write_text("interrupted")
            mock_stage = runner.side_effect
            def stage(run, name, jobs, env):
                verify.preserve_attempt(run, name, folder)
                mock_stage(run, name, jobs, env)
            runner.side_effect = stage
            runner.reset_mock()
            verify.replay(1, out)
            runner.assert_called_once_with(out, "initial", 1, None)
            saved, = (out / "attempts").iterdir()
            self.assertEqual((saved / "initial.log").read_text(), "interrupted")
            self.assertTrue((saved / "initial/verification.json").is_file())
            self.assertTrue(receipt.is_file())

    def test_incomplete_completed_receipt_is_preserved(self):
        with self.completed_run() as (out, receipt, runner):
            complete = json.loads(receipt.read_text())
            for field in complete:
                with self.subTest(missing=field):
                    incomplete = {k: v for k, v in complete.items() if k != field}
                    receipt.write_text(json.dumps(incomplete))
                    original = receipt.read_bytes()
                    runner.reset_mock()
                    with self.assertRaisesRegex(ValueError, "Invalid completed receipt"):
                        verify.replay(1, out)
                    runner.assert_not_called()
                    self.assertEqual(receipt.read_bytes(), original)

    def test_mismatched_completed_receipt_is_preserved(self):
        with self.completed_run() as (out, receipt, runner):
            complete = json.loads(receipt.read_text())
            mutations = {
                "run_directory": "runs/another-run", "release_archives": {},
                "status": "incomplete", "completed_utc": "2026-11-27T12:00:00",
                "device": "", "environment": {}, "weighted_sum_backend": {},
                "baseline_stages": {"initial": {"matched": 96, "sha256": {}}},
                "baseline_files_matched": 95, "routing_tables_matched": "7",
                "routing_sha256": {},
            }
            for field, value in mutations.items():
                with self.subTest(field=field):
                    receipt.write_text(json.dumps({**complete, field: value}))
                    original = receipt.read_bytes()
                    runner.reset_mock()
                    with self.assertRaisesRegex(ValueError, "Invalid completed receipt"):
                        verify.replay(1, out)
                    runner.assert_not_called()
                    self.assertEqual(receipt.read_bytes(), original)

    def test_log_cannot_be_truncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / "stage.log"
            log.write_text("first failure\n")
            child = Mock(stdout=io.StringIO("retry\n"))
            child.wait.return_value = 0
            with patch.object(verify, "ROOT", root), patch.object(verify.subprocess, "Popen", return_value=child):
                with self.assertRaises(FileExistsError):
                    verify.run_logged(["mock"], root, log)
            self.assertEqual(log.read_text(), "first failure\n")

    def test_failed_attempts_keep_logs_with_or_without_outputs(self):
        for creates_output in (False, True):
            with self.subTest(creates_output=creates_output), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)

                def attempt(command, cwd, log, env):
                    log.write_text("failed\n")
                    if creates_output:
                        source = Path(command[command.index("--out") + 1]) / "initial"
                        source.mkdir(parents=True)
                        (source / "partial.txt").write_text("partial")
                    raise subprocess.CalledProcessError(1, command)

                with patch.object(verify, "run_logged", side_effect=attempt):
                    with self.assertRaises(subprocess.CalledProcessError):
                        verify.run_stage(out, "initial", 1)
                with patch.object(verify, "run_logged", side_effect=lambda command, cwd, log, env: log.write_text("retry\n")):
                    verify.run_stage(out, "initial", 1)
                slots = list((out / "attempts").iterdir())
                self.assertEqual(len(slots), 1)
                self.assertEqual((slots[0] / "initial.log").read_text(), "failed\n")
                self.assertEqual((out / "initial.log").read_text(), "retry\n")
                self.assertEqual((slots[0] / "initial/partial.txt").exists(), creates_output)

    @contextmanager
    def completed_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            routing = root / "load-routing"
            (routing / "reference").mkdir(parents=True)
            (routing / "results").mkdir()
            (root / "verification").mkdir()
            historical_receipt = root / "verification/local-replay.json"
            historical_receipt.write_text("historical receipt\n")
            original_open = Path.open

            def guarded_open(path, mode="r", *args, **kwargs):
                if path == historical_receipt and any(flag in mode for flag in "wax+"):
                    self.fail("Attempted to write the historical receipt")
                return original_open(path, mode, *args, **kwargs)
            expected = {f"file-{i}": verify.sha256(historical_receipt) for i in range(96)}
            (routing / "reference/fresh_baseline_replay.json").write_text(json.dumps(
                {"stage_verifications": {"initial": {"sha256": expected}}}))
            for i in range(7):
                (routing / "results" / f"table-{i}.csv").write_text("synthetic\n")

            def stage(out, name, jobs, env=None):
                if name == "routing":
                    verify.shutil.copytree(routing / "results", out / "routing")
                else:
                    folder = out / "baseline" / name
                    (folder / "generated").mkdir(parents=True)
                    for key in expected:
                        (folder / "generated" / key).write_text("historical receipt\n")
                    (folder / "verification.json").write_text(json.dumps(
                        {"status": "pass", "sha256": expected, "identical_files": 96}))

            with patch.multiple(verify, ROOT=root, ROUTING=routing, STAGES=("initial",)), \
                    patch.object(verify, "check_inputs"), \
                    patch.object(verify, "reference_environment", return_value=(None, {
                        "method": "native CBLAS",
                        "native": {k: "a" * 64 for k in ("2", "3", "7", "40")},
                        "selected": {k: "a" * 64 for k in ("2", "3", "7", "40")},
                    })), \
                    patch.object(verify, "version", return_value="mock"), \
                    patch.object(Path, "open", guarded_open), \
                    patch.object(verify.subprocess, "check_output", return_value="mock compiler\n"), \
                    patch.object(verify, "run_stage", side_effect=stage) as runner:
                verify.replay(1, None)
                self.assertEqual(historical_receipt.read_text(), "historical receipt\n")
                out, = (root / "runs").iterdir()
                receipt = out / "verified.json"
                yield out, receipt, runner

    def test_replay_preserves_historical_and_completed_receipts(self):
        with self.completed_run() as (out, receipt, runner):
            original = receipt.read_bytes()
            runner.reset_mock()
            verify.replay(1, out)
            self.assertEqual(receipt.read_bytes(), original)
            runner.assert_not_called()
            product = out / "baseline/initial/generated/file-0"
            product.write_text("changed")
            with self.assertRaisesRegex(ValueError, "On-disk output differs"):
                verify.replay(1, out)
            product.write_text("historical receipt\n")
            (out / "routing/table-0.csv").write_text("changed")
            with self.assertRaises(ValueError):
                verify.replay(1, out)
            runner.assert_not_called()
            self.assertEqual(receipt.read_bytes(), original)
            (out / "routing/table-0.csv").write_text("synthetic\n")
            (out / "baseline/initial/verification.json").unlink()
            with self.assertRaisesRegex(ValueError, "missing its stage receipt"):
                verify.replay(1, out)
            runner.assert_not_called()
            self.assertEqual(receipt.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
