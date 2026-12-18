"""Host-only, offline contracts. No real mod execution or OS image."""

import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import run_mod as runner


class AgentTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.report = {}

    def collect(self, data):
        def proc(argv, **kwargs):
            fake = Mock()
            fake.stdout = io.BytesIO(
                data if argv[-1].endswith("result.json") else b"fixture"
            )
            from contextlib import nullcontext

            return nullcontext(fake)

        with patch.object(runner.sp, "Popen", side_effect=proc):
            return runner.collect(self.root / "unused", self.root, self.report)

    def test_positive_does_not_claim_behavior(self):
        self.assertEqual(self.collect(b'{"stage":"initialized","code":0}'), 0)
        self.assertEqual(self.report["mod_test"], "initialization_reported")
        self.assertEqual((self.root / "mod.log").read_bytes(), b"fixture")

    def test_refused(self):
        self.assertEqual(self.collect(b'{"stage":"init_refused","code":4}'), 2)

    def test_false_is_not_zero(self):
        self.assertEqual(self.collect(b'{"stage":"initialized","code":false}'), 2)

    def test_missing_report(self):
        with self.assertRaises(RuntimeError):
            self.collect(b"")

    def test_corrupt_report(self):
        with self.assertRaises(json.JSONDecodeError):
            self.collect(b"{")

    def test_no_metadata_path_traversal(self):
        source = self.root / "bad.wh.cpp"
        source.write_text("// ==WindhawkMod==\n// @id ../escape\n// ==/WindhawkMod==\n")
        with patch.object(runner.builder, "build") as build:
            with self.assertRaises(ValueError):
                runner.compile_mod(source, self.root, self.root, self.report, {})
            build.assert_not_called()

    def test_qmp_event_before_response(self):
        proc = Mock(
            stdin=io.StringIO(),
            stdout=io.StringIO('{"event":"RESET"}\n{"return":{}}\n'),
        )
        self.assertEqual(runner.qmp(proc, "qmp_capabilities"), {})

    def test_qmp_error(self):
        with self.assertRaises(RuntimeError):
            runner.qmp(
                Mock(
                    stdin=io.StringIO(),
                    stdout=io.StringIO('{"error":{"desc":"failed"}}\n'),
                ),
                "quit",
            )


if __name__ == "__main__":
    unittest.main()
