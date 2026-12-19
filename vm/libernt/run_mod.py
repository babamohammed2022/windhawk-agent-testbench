"""Opt-in, single-use LiberNT Win32 shim initialization probe (Linux)."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import time

import lab
import system

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from awt import builder, metadata


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_mod(source, work, out, result, settings):
    text = source.read_text(encoding="utf-8")
    mid = metadata.parse_metadata(text)["raw"].get("id", "")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", mid):
        raise ValueError("Expected a simple explicit @id")
    result.update(mod_id=mid, source_sha256=digest(source))
    built = builder.build(str(source), sandbox=str(work), settings_override=settings)
    (out / "build.json").write_text(json.dumps(built, indent=2, default=str))
    if not built["ok"]:
        raise RuntimeError("Compilation failed; inspect build.json")
    if built["settings_override_unknown"]:
        raise ValueError("Unknown settings; inspect build.json")
    payload = work / "payload"
    payload.mkdir()
    shutil.copyfile(built["dll"], payload / "mod.dll")
    shutil.copyfile(built["settings_json"], payload / "settings.json")
    result.update(
        dll_sha256=digest(payload / "mod.dll"),
        settings_sha256=digest(payload / "settings.json"),
    )
    sp.run(
        [
            "x86_64-w64-mingw32-gcc",
            "-Os",
            "-s",
            "-mwindows",
            str(HERE / "probe.c"),
            "-o",
            str(payload / "go.exe"),
        ],
        check=True,
    )
    pthread = Path(
        sp.check_output(
            ["x86_64-w64-mingw32-g++", "-print-file-name=libwinpthread-1.dll"],
            text=True,
        ).strip()
    )
    if pthread.is_absolute() and pthread.is_file():
        shutil.copyfile(pthread, payload / "libwinpthread-1.dll")
    return payload


def qmp(proc, command, **args):
    proc.stdin.write(json.dumps({"execute": command, "arguments": args}) + "\n")
    proc.stdin.flush()
    while True:
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("QEMU disconnected")
        msg = json.loads(line)
        if "error" in msg:
            raise RuntimeError(str(msg["error"]))
        if "return" in msg:
            return msg["return"]


def send(proc, *keys):
    qmp(
        proc,
        "send-key",
        keys=[{"type": "qcode", "data": k} for k in keys],
        **{"hold-time": 80},
    )
    time.sleep(0.2)


def boot(disk, firmware, out, args, result):
    cmd = [
        "qemu-system-x86_64",
        "-cpu",
        "max",
        "-m",
        "1280",
        "-nic",
        "none",
        "-display",
        "none",
        "-monitor",
        "none",
        "-serial",
        "none",
        "-qmp",
        "stdio",
        "-no-reboot",
        "-bios",
        str(firmware),
        "-drive",
        "file="
        + str(disk).replace(",", ",,")
        + ",format=vpc,if=ide,cache=writethrough",
    ]
    with (out / "qemu.log").open("w") as err, sp.Popen(
        cmd, stdin=sp.PIPE, stdout=sp.PIPE, stderr=err, text=True
    ) as proc:
        try:
            if "QMP" not in json.loads(proc.stdout.readline()):
                raise RuntimeError("No QMP greeting")
            qmp(proc, "qmp_capabilities")
            time.sleep(args.boot_wait)
            qmp(proc, "screendump", filename=str(out / "before.ppm"))
            result["stage"] = "launch"
            send(proc, "meta_l", "r")
            time.sleep(2)
            for k in [
                ("d",),
                ("shift", "semicolon"),
                ("backslash",),
                ("b",),
                ("d",),
                ("backslash",),
                ("g",),
                ("o",),
                ("dot",),
                ("e",),
                ("x",),
                ("e",),
                ("ret",),
            ]:
                send(proc, *k)
            time.sleep(args.observe)
            qmp(proc, "screendump", filename=str(out / "after.ppm"))
            qmp(proc, "quit")
            proc.wait(timeout=12)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def collect(disk, out, result):
    for name, limit in [("result.json", 4096), ("mod.log", 1048576)]:
        with (out / name).open("wb") as f, sp.Popen(
            ["mtype", "-i", f"{disk}@@{system.BASE+lab.OFFSET}", "::/BD/" + name],
            stdout=sp.PIPE,
            stderr=sp.DEVNULL,
        ) as p:
            try:
                data = p.stdout.read(limit + 1)
                if len(data) > limit:
                    result["truncated_" + name] = True
                f.write(data[:limit])
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait()
    raw = (out / "result.json").read_text()
    if not raw:
        raise RuntimeError(
            "No guest report: inspect screenshots, try a longer --boot-wait"
        )
    guest = json.loads(raw)
    result["guest"] = guest
    if guest == {"stage": "initialized", "code": 0} and type(guest["code"]) is int:
        result["mod_test"] = "initialization_reported"
        return 0
    result["mod_test"] = "not_confirmed"
    return 2


def timeout(*_):
    raise TimeoutError("Overall deadline exceeded")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--archive", type=Path)
    p.add_argument("--firmware", type=Path)
    p.add_argument("--settings", type=Path)
    p.add_argument("--trusted-source", action="store_true", required=True)
    p.add_argument("--build-only", action="store_true")
    p.add_argument("--boot-wait", type=int, default=180)
    p.add_argument("--observe", type=int, default=15)
    p.add_argument("--timeout", type=int, default=600)
    args = p.parse_args()
    if not args.build_only and not (args.archive and args.firmware):
        p.error("provide --archive and --firmware or --build-only")
    if min(args.boot_wait, args.observe, args.timeout) < 1:
        p.error("expected positive time limits")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    result = {
        "schema": 1,
        "target": "libernt-x64",
        "stage": "compile",
        "mod_test": "not_run",
        "windows_validation": "required",
        "functional_behavior": "not_verified",
    }
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(args.timeout)
    try:
        opts = json.loads(args.settings.read_text()) if args.settings else {}
        if not isinstance(opts, dict):
            raise ValueError("settings must be a JSON object")
        with tempfile.TemporaryDirectory(dir=out) as td:
            work = Path(td)
            payload = compile_mod(args.source.resolve(), work, out, result, opts)
            if args.build_only:
                result["stage"] = "compiled_only"
                return 0
            result["stage"] = "provision"
            lab.build(payload, work / "data.vhd", probe=True)
            system.combine(args.archive, work / "data.vhd", work / "guest.vhd")
            result.update(
                stage="boot",
                archive_sha256=system.ZIP,
                boot_wait=args.boot_wait,
                observe=args.observe,
            )
            boot(work / "guest.vhd", args.firmware.resolve(), out, args, result)
            result["stage"] = "collect"
            rc = collect(work / "guest.vhd", out, result)
            result["stage"] = "complete"
            return rc
    except Exception as e:
        result["error"] = str(e)[:1000]
        return 1
    finally:
        signal.alarm(0)
        (out / "report.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result))


if __name__ == "__main__":
    sys.exit(main())
