"""Longitudinal monitor: discover subjects, ingest reports, and publish deltas.

The monitor couples to the testbench only through JSON reports and an external
argv command template; it imports no runner, builder, verdict, or backend code.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import shlex
import sqlite3
import subprocess
import sys

from awt.manifest import Manifest, utc_now
from awt.publish import render_issue_body, render_summary_md, write_dashboard, write_json_feed, write_text_atomic

GREEN_LEVELS = {"public_hooks_verified", "verified"}
RED_LEVELS = {"build_failed", "load_failed", "crashed", "failed", "broken"}
# The report module's complete known verdict ladder. Unknown levels fail safe.
LEVEL_RANK = {"not_executed": 0, "build_failed": 1, "load_failed": 2,
              "crashed": 3, "loads_no_crash": 4, "public_hooks_verified": 5,
              "verified": 5, "failed": 1, "broken": 1}
_HEALTH_ORDER = {"green": 0, "grey": 1, "yellow": 2, "red": 3}


def health_of(level, changed):
    if changed == "regression" or level in RED_LEVELS:
        return "red"
    if level == "not_executed":
        return "grey"
    if level in GREEN_LEVELS:
        return "green"
    return "yellow"


def feed_health(entries):
    if not entries:
        return "grey"
    return max((e.get("health", "yellow") for e in entries), key=lambda h: _HEALTH_ORDER.get(h, 2))


def classify_change(previous_level, new_level):
    if previous_level is None:
        return "new"
    if previous_level == "not_executed" or new_level == "not_executed":
        return "unchanged"
    old_rank, new_rank = LEVEL_RANK.get(previous_level), LEVEL_RANK.get(new_level)
    if old_rank is None or new_rank is None:
        return "unchanged"
    if new_rank < old_rank:
        return "regression"
    if new_rank > old_rank:
        return "improvement"
    return "unchanged"


def harness_fingerprint(root):
    digest = hashlib.sha256()
    base = os.path.join(root, "awt")
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames.sort()
        for name in sorted(filenames):
            if name.endswith(".py"):
                path = os.path.join(dirpath, name)
                # Avoid cross-drive relpath failures; names are stable under root.
                rel = os.path.abspath(path)[len(os.path.abspath(root).rstrip(os.sep)) + 1:].replace(os.sep, "/")
                digest.update(rel.encode("utf-8"))
                try:
                    with open(path, "rb") as fh:
                        digest.update(fh.read())
                except OSError:
                    digest.update(b"<unreadable>")
    return digest.hexdigest()


def load_report(path):
    """Read v1 JSON defensively. Every malformed/unreadable file is data, not fatal."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return {"ok": False, "path": path, "error": type(exc).__name__}
    if not isinstance(data, dict):
        return {"ok": False, "path": path, "error": "not_a_json_object"}
    level = "unknown"
    verdict = data.get("verdict")
    if isinstance(verdict, dict) and isinstance(verdict.get("level"), str) and verdict["level"].strip():
        level = verdict["level"].strip().lower()
    subject, version = None, "unknown"
    mod = data.get("mod")
    if isinstance(mod, dict):
        for key in ("id", "name", "title"):
            value = mod.get(key)
            if isinstance(value, str) and value.strip():
                subject = value.strip()
                break
        for key in ("version", "mod_version"):
            value = mod.get(key)
            if value is not None and str(value).strip():
                version = str(value).strip()
                break
    elif isinstance(mod, str) and mod.strip():
        subject = mod.strip()
    if subject is None and isinstance(data.get("subject"), str) and data["subject"].strip():
        subject = data["subject"].strip()
    if subject is None:
        subject = os.path.splitext(os.path.basename(path))[0]
    environment = "unknown"
    run = data.get("run")
    env = data.get("environment")
    runner = run.get("backend") if isinstance(run, dict) else None
    arch = env.get("architecture") if isinstance(env, dict) else None
    if not arch and isinstance(mod, dict):
        arch = mod.get("architecture")
    parts = [str(p) for p in (runner, arch) if isinstance(p, (str, int)) and str(p).strip()]
    if parts:
        environment = "-".join(parts)
    return {"ok": True, "path": path, "subject": subject, "subject_version": version,
            "environment": environment, "level": level}


def discover_remote_index(url, timeout_seconds=20):
    """Optional network discovery; disabled by AWT_OFFLINE and never raises."""
    if os.environ.get("AWT_OFFLINE", "").strip().lower() not in ("", "0", "false", "no"):
        return [], {"code": "offline", "source": url, "detail": "AWT_OFFLINE is set"}
    try:
        import urllib.request
        request = urllib.request.Request(url, headers={"User-Agent": "awt-monitor/1"})
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if isinstance(payload, list):
            return [str(item) for item in payload], None
        return [], {"code": "source_unexpected_shape", "source": url, "detail": type(payload).__name__}
    except Exception as exc:  # dead discovery sources must never fail a sweep
        return [], {"code": "source_unavailable", "source": url, "detail": type(exc).__name__}


def list_subjects(command, timeout_seconds):
    try:
        argv = shlex.split(command)
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_seconds, check=False)
        if completed.returncode != 0:
            return [], {"code": "subjects_cmd_failed", "source": "subjects command", "detail": "exit " + str(completed.returncode)}
        return [line.strip() for line in completed.stdout.splitlines()
                if line.strip() and not line.lstrip().startswith("#")], None
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        return [], {"code": "subjects_cmd_error", "source": "subjects command", "detail": type(exc).__name__}


def discover_subject_files(root, directory, notes):
    """Find .wh.cpp sources and use their content hash as the sweep version."""
    base = directory if os.path.isabs(directory) else os.path.join(root, directory)
    base = os.path.abspath(base)
    root_abs = os.path.abspath(root).rstrip(os.sep)
    prefix = root_abs + os.sep
    found = []

    def walk_error(exc):
        notes.append({"code": "subjects_dir_unreadable",
                      "source": os.path.basename(getattr(exc, "filename", "") or directory),
                      "detail": type(exc).__name__})

    if not os.path.isdir(base):
        notes.append({"code": "subjects_dir_unreadable", "source": os.path.basename(directory),
                      "detail": "directory_not_found"})
        return found
    for dirpath, dirnames, filenames in os.walk(base, onerror=walk_error):
        dirnames[:] = sorted(name for name in dirnames if not name.startswith("."))
        for name in sorted(filenames):
            if not name.endswith(".wh.cpp"):
                continue
            path = os.path.abspath(os.path.join(dirpath, name))
            if not path.startswith(prefix):
                notes.append({"code": "subject_outside_root", "source": name,
                              "detail": "source is outside repository root"})
                continue
            try:
                digest = hashlib.sha256()
                with open(path, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        digest.update(chunk)
            except OSError as exc:
                notes.append({"code": "subject_unreadable", "source": name,
                              "detail": type(exc).__name__})
                continue
            subject = path[len(prefix):].replace(os.sep, "/")
            found.append(subject + "\tsha256-" + digest.hexdigest())
    return found


def run_subject(command_template, subject, report_path, timeout_seconds):
    """Run trusted template argv with untrusted subject as a single argument."""
    try:
        argv = [part.format(subject=subject, report=report_path) for part in command_template]
    except (KeyError, IndexError, ValueError) as exc:
        return False, {"code": "run_cmd_template_error", "source": "subject", "detail": type(exc).__name__}
    if not argv:
        return False, {"code": "run_cmd_template_error", "source": "subject", "detail": "empty command"}
    legacy_cli = any(part == "awt.cli" for part in command_template)
    default_report = ".sandbox/report.json"
    previous_signature = None
    if legacy_cli:
        try:
            stat = os.stat(default_report)
            previous_signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except OSError:
            pass
    try:
        os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_seconds, check=False)
    except subprocess.TimeoutExpired:
        return False, {"code": "run_timeout", "source": "subject", "detail": str(timeout_seconds) + "s"}
    except OSError as exc:
        return False, {"code": "run_os_error", "source": "subject", "detail": type(exc).__name__}
    except ValueError as exc:
        return False, {"code": "run_cmd_error", "source": "subject", "detail": type(exc).__name__}
    # The repository CLI writes its report to .sandbox/report.json and does not
    # expose a report flag. Copy that result into monitor state, never trust an
    # old output: callers remove it immediately before launching the command.
    if legacy_cli and not os.path.isfile(report_path) and os.path.isfile(default_report):
        try:
            stat = os.stat(default_report)
            current_signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            if previous_signature == current_signature:
                return False, {"code": "run_no_fresh_report", "source": "subject", "detail": "CLI report was not updated"}
            with open(default_report, "rb") as src:
                payload = src.read()
            tmp = report_path + ".tmp"
            with open(tmp, "wb") as dst:
                dst.write(payload)
            os.replace(tmp, report_path)
        except OSError as exc:
            return False, {"code": "run_report_copy_error", "source": "subject", "detail": type(exc).__name__}
    if not os.path.isfile(report_path):
        return False, {"code": "run_no_report", "source": "subject", "detail": "exit " + str(completed.returncode)}
    return True, None


def build_feed(entries, notes, fingerprint):
    return {"schema": "awt-monitor-feed/1", "data_untrusted": True, "generated_utc": utc_now(),
            "harness_fingerprint": fingerprint, "health": feed_health(entries), "entries": entries, "notes": notes}


def ingest_reports(report_paths, manifest, notes):
    entries = []
    for path in report_paths:
        report = load_report(path)
        if not report.get("ok"):
            notes.append({"code": "report_unreadable", "source": os.path.basename(path), "detail": report.get("error", "")})
            continue
        subject, version, environment, level = (report[k] for k in
            ("subject", "subject_version", "environment", "level"))
        previous = manifest.find_previous_level(subject, version)
        changed = classify_change(previous, level)
        manifest.upsert_discovered(subject, version, environment)
        manifest.mark_tested(subject, version, environment, level, changed, path)
        entries.append({"subject": subject, "subject_version": version, "environment": environment,
                        "level": level, "changed": changed, "health": health_of(level, changed),
                        "report_path": os.path.basename(path)})
    return entries


def _safe_report_path(raw_dir, subject, version):
    token = hashlib.sha256((subject + "\0" + version).encode("utf-8", "replace")).hexdigest()[:24]
    return os.path.join(raw_dir, token + ".json")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m awt.monitor", description="Sweep subjects, diff against the manifest, publish feeds.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--state-dir", default=os.path.join(".cache", "monitor"))
    parser.add_argument("--from-reports", action="append", default=[], metavar="GLOB")
    parser.add_argument("--subjects-file", default=None)
    parser.add_argument("--subjects-dir", action="append", default=[],
                        help="recursively sweep .wh.cpp files; content hashes detect source changes")
    parser.add_argument("--subjects-cmd", default=None)
    parser.add_argument("--run-cmd", default=None, help="shlex argv template placeholders: {subject} {report}")
    parser.add_argument("--run-timeout", type=int, default=900)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)
    state_dir = args.state_dir if os.path.isabs(args.state_dir) else os.path.join(root, args.state_dir)
    raw_dir = os.path.join(state_dir, "raw")
    try:
        os.makedirs(raw_dir, exist_ok=True)
    except OSError as exc:
        print("awt-monitor: state directory error: " + type(exc).__name__, file=sys.stderr)
        return 1

    notes, report_paths, subject_lines = [], [], []
    aliases = {}
    for pattern in args.from_reports:
        matched = sorted(glob.glob(pattern))
        if not matched:
            notes.append({"code": "no_reports_matched", "source": os.path.basename(pattern), "detail": ""})
        report_paths.extend(matched)
    if args.subjects_file:
        try:
            with open(args.subjects_file, "r", encoding="utf-8") as fh:
                subject_lines.extend(line.strip() for line in fh if line.strip() and not line.lstrip().startswith("#"))
        except OSError as exc:
            notes.append({"code": "subjects_file_unreadable", "source": os.path.basename(args.subjects_file), "detail": type(exc).__name__})
    for directory in args.subjects_dir:
        subject_lines.extend(discover_subject_files(root, directory, notes))
    if args.subjects_cmd:
        listed, note = list_subjects(args.subjects_cmd, args.run_timeout)
        subject_lines.extend(listed)
        if note:
            notes.append(note)
    if subject_lines and not args.run_cmd:
        parser.error("--subjects-file/--subjects-cmd require --run-cmd")

    try:
        template = shlex.split(args.run_cmd) if args.run_cmd else []
    except ValueError as exc:
        template = []
        notes.append({"code": "run_cmd_template_error", "source": "run command", "detail": type(exc).__name__})
    try:
        with Manifest(os.path.join(state_dir, "manifest.sqlite")) as manifest:
            fingerprint = harness_fingerprint(root)
            old_fp = manifest.get_harness_fingerprint()
            if old_fp is not None and old_fp != fingerprint:
                notes.append({"code": "harness_changed", "source": "awt", "detail": "all results re-tested"})
                if not args.full:
                    manifest.reset_for_retest()
            manifest.set_harness_fingerprint(fingerprint)
            for line in subject_lines:
                subject, _, version = line.partition("\t")
                subject, version = subject.strip(), version.strip() or "unknown"
                if not subject:
                    notes.append({"code": "empty_subject", "source": "subjects file", "detail": "line skipped"})
                    continue
                if not args.full and version != "unknown" and manifest.was_tested(subject, version):
                    notes.append({"code": "skipped_already_tested", "source": "subject", "detail": version})
                    continue
                report_path = _safe_report_path(raw_dir, subject, version)
                # Remove only monitor-owned previous output to avoid ingesting stale reports.
                try:
                    if os.path.exists(report_path):
                        os.unlink(report_path)
                except OSError as exc:
                    notes.append({"code": "stale_report_cleanup_error", "source": "subject", "detail": type(exc).__name__})
                ok, note = run_subject(template, subject, report_path, args.run_timeout)
                if note:
                    notes.append(note)
                if ok:
                    report_paths.append(report_path)
                    aliases[report_path] = (subject, version)
            entries = ingest_reports(report_paths, manifest, notes)
            # Keep a second lookup key for the swept source path so the next
            # scheduled run can skip it even though reports identify mods by id.
            for report_path, (source_subject, source_version) in aliases.items():
                report = load_report(report_path)
                if report.get("ok"):
                    previous = manifest.find_previous_level(source_subject, source_version)
                    changed = classify_change(previous, report["level"])
                    manifest.upsert_discovered(source_subject, source_version, report["environment"])
                    manifest.mark_tested(source_subject, source_version, report["environment"],
                                         report["level"], changed, report_path)
            if args.publish and entries:
                manifest.mark_published((e["subject"], e["subject_version"], e["environment"]) for e in entries)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print("awt-monitor: harness error: " + type(exc).__name__, file=sys.stderr)
        return 1

    feed = build_feed(entries, notes, fingerprint)
    try:
        write_json_feed(feed, os.path.join(state_dir, "feed.json"))
        write_dashboard(feed, os.path.join(state_dir, "dashboard.html"))
        write_text_atomic(os.path.join(state_dir, "issue-body.md"), render_issue_body(feed))
        write_text_atomic(os.path.join(state_dir, "summary.md"), render_summary_md(feed))
    except OSError as exc:
        print("awt-monitor: output error: " + type(exc).__name__, file=sys.stderr)
        return 1
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        try:
            try:
                with open(github_output, "r", encoding="utf-8") as fh:
                    previous_output = fh.read()
            except FileNotFoundError:
                previous_output = ""
            regression = any(entry.get("changed") == "regression" for entry in entries)
            write_text_atomic(github_output, previous_output + "health=" + feed["health"] +
                              "\nregression=" + ("true" if regression else "false") + "\n")
        except OSError:
            pass
    print("awt-monitor: " + str(len(entries)) + " entries, health=" + feed["health"] + ", outputs in " + state_dir)
    if not entries or all(entry["level"] == "not_executed" for entry in entries):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
