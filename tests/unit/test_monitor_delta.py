"""Delta and health semantics: regressions fail safe, never cry wolf."""
import json
import os
import tempfile

from awt.manifest import Manifest
from awt.monitor import (build_feed, classify_change, discover_subject_files,
                         feed_health, health_of, ingest_reports, load_report)


def test_classify_change_ladder():
    assert classify_change(None, "public_hooks_verified") == "new"
    assert classify_change("public_hooks_verified", "build_failed") == "regression"
    assert classify_change("build_failed", "public_hooks_verified") == "improvement"
    assert classify_change("public_hooks_verified", "public_hooks_verified") == "unchanged"


def test_unknown_and_not_executed_levels_fail_safe():
    assert classify_change("public_hooks_verified", "some_future_level") == "unchanged"
    assert classify_change("some_past_level", "build_failed") == "unchanged"
    assert classify_change("public_hooks_verified", "not_executed") == "unchanged"
    assert health_of("some_future_level", "unchanged") == "yellow"
    assert health_of("not_executed", "new") == "grey"


def test_health_and_feed_health():
    assert health_of("public_hooks_verified", "new") == "green"
    assert health_of("not_executed", "new") == "grey"
    assert health_of("public_hooks_verified", "regression") == "red"
    assert feed_health([{"health": "green"}, {"health": "grey"}]) == "grey"
    assert feed_health([{"health": "red"}]) == "red"
    assert feed_health([]) == "grey"


def test_load_report_never_raises_and_uses_repository_schema():
    with tempfile.TemporaryDirectory() as tmp:
        garbage = os.path.join(tmp, "garbage.json")
        with open(garbage, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        assert load_report(garbage)["ok"] is False
        empty = os.path.join(tmp, "empty.json")
        with open(empty, "w", encoding="utf-8") as fh:
            json.dump({}, fh)
        report = load_report(empty)
        assert report["ok"] and report["level"] == "unknown" and report["subject"] == "empty"
        good = os.path.join(tmp, "good.json")
        with open(good, "w", encoding="utf-8") as fh:
            json.dump({"verdict": {"level": "public_hooks_verified"},
                       "mod": {"id": "my-mod", "version": "2.1", "architecture": "x86-64"},
                       "run": {"backend": "wine"}, "environment": {}}, fh)
        report = load_report(good)
        assert report["ok"] and report["level"] == "public_hooks_verified"
        assert report["subject"] == "my-mod" and report["environment"] == "wine-x86-64"


def test_fixture_delta_and_repeat_is_unchanged():
    base = os.path.join(os.path.dirname(__file__), "fixtures", "monitor", "reports")
    with tempfile.TemporaryDirectory() as tmp:
        with Manifest(os.path.join(tmp, "manifest.sqlite")) as manifest:
            first = ingest_reports([os.path.join(base, "verified.json")], manifest, [])
            assert first[0]["changed"] == "new"
            # Same identity/version with a worse report is a genuine regression.
            broken = os.path.join(tmp, "broken.json")
            with open(broken, "w", encoding="utf-8") as fh:
                json.dump({"verdict": {"level": "build_failed"},
                           "mod": {"id": "fixture-mod", "version": "1.0"},
                           "run": {"backend": "wine"}}, fh)
            delta = ingest_reports([broken], manifest, [])
            assert delta[0]["changed"] == "regression" and delta[0]["health"] == "red"
            repeated = ingest_reports([broken], manifest, [])
            assert repeated[0]["changed"] == "unchanged"


def test_subject_directory_discovery_tracks_source_content():
    with tempfile.TemporaryDirectory() as tmp:
        source_dir = os.path.join(tmp, "examples", "nested")
        os.makedirs(source_dir)
        source = os.path.join(source_dir, "sample.wh.cpp")
        with open(source, "w", encoding="utf-8") as fh:
            fh.write("// v1\n")
        notes = []
        first = discover_subject_files(tmp, "examples", notes)
        assert len(first) == 1 and not notes
        subject, version = first[0].split("\t", 1)
        assert subject == "examples/nested/sample.wh.cpp"
        assert version.startswith("sha256-")
        with open(source, "w", encoding="utf-8") as fh:
            fh.write("// v2\n")
        second = discover_subject_files(tmp, "examples", notes)
        assert second[0].split("\t", 1)[1] != version


def test_build_feed_shape():
    feed = build_feed([{"health": "green"}], [], "f" * 64)
    assert feed["schema"] == "awt-monitor-feed/1" and feed["data_untrusted"] is True
    assert feed["health"] == "green"
