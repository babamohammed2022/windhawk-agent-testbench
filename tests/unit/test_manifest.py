"""Unit tests for awt.manifest — pure stdlib, offline."""
import os
import tempfile

from awt.manifest import Manifest, utc_now


def test_utc_now_format():
    value = utc_now()
    assert value.endswith("Z") and "T" in value


def test_discover_is_idempotent_and_tested_transitions():
    with tempfile.TemporaryDirectory() as tmp:
        with Manifest(os.path.join(tmp, "m.sqlite")) as manifest:
            manifest.upsert_discovered("modA", "1.0", "wine-x64")
            manifest.upsert_discovered("modA", "1.0", "wine-x64")
            assert manifest.get_entry("modA", "1.0", "wine-x64")["state"] == "discovered"
            assert not manifest.was_tested("modA", "1.0")
            manifest.mark_tested("modA", "1.0", "wine-x64", "verified", "new", "r.json")
            assert manifest.was_tested("modA", "1.0")
            assert manifest.find_previous_level("modA", "1.0") == "verified"
            manifest.mark_published([("modA", "1.0", "wine-x64")])
            assert manifest.get_entry("modA", "1.0", "wine-x64")["state"] == "published"


def test_harness_fingerprint_roundtrip_and_reset():
    with tempfile.TemporaryDirectory() as tmp:
        with Manifest(os.path.join(tmp, "m.sqlite")) as manifest:
            assert manifest.get_harness_fingerprint() is None
            manifest.set_harness_fingerprint("abc")
            manifest.set_harness_fingerprint("def")
            assert manifest.get_harness_fingerprint() == "def"
            manifest.upsert_discovered("m", "1", "e")
            manifest.mark_tested("m", "1", "e", "verified", "new", "r.json")
            manifest.mark_published([("m", "1", "e")])
            manifest.reset_for_retest()
            assert manifest.get_entry("m", "1", "e")["state"] == "discovered"
            assert not manifest.was_tested("m", "1")
