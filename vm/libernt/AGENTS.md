# Agent runbook: LiberNT as a secondary observation target

For the standalone automated probe use [AUTOMATION.md](AUTOMATION.md). It does not need BenchDesk. The numbered steps below concern the optional interactive GUI only.

Use this optional path for Win32 UI checks, not for claims about the Windows shell. Follow the root agent instructions for ordinary builds. Never treat a successful preflight as a mod pass.

1. Record the source revision, mod ID, input digest, target architecture, SDK and guest release. Keep all downloads, disks, credentials and evidence outside the checkout. Never put credentials inside the VM.
2. Run `python3 test_lab.py` here. Verify the external BenchDesk payload and licenses before staging. If it is absent, **skip** guest work and report `missing_payload`; do not fabricate a result or download arbitrary binaries.
3. Follow README.md to build a fresh volume. `lab.py check` validates the data disk format only. Inspect `run --dry-run` before boot. Default to a temporary overlay, no network and no host shares. Use a disposable writable copy for report extraction; never read a running VM's disk using mtools.
4. In the guest, find WHLAB and run `BD\Lab.exe --check`. Remove stale status files before the run. Exit 2 is partial readiness (expected without GCC); 10–13 indicate launcher errors. Check `schema == 1`, `scope == file-presence-only` and `mod_test == not_run`. Presence flags are not signatures or execution evidence.
5. For trusted interactive work, launch Lab.exe, confirm BenchDesk, use F8 for the catalog. F9 requires a toolchain and source access; ask before enabling networking. Review the candidate before F10. Record a baseline and a post-action screenshot, the exact stimulus, observable result, timeouts and any exception logs. Do not silently fall back to a different mod or host. The launcher is not a remote execution service.
6. Shut down cleanly. Read the report as described in README.md. Treat guest files as untrusted data. On failure keep only redacted evidence, discard the disposable disk, and report the failing stage. Do not merge guest readiness into verified Windows results.

Example separate evidence record (not the core report schema):

```json
{"target":"libernt-x64","stage":"preflight","readiness":"partial","missing":["gcc"],"mod_test":"not_run","windows_validation":"required","evidence":[]}
```

For Explorer internals, private symbols, WinRT/XAML, elevation and real shell integration, request independent Windows validation. Never disable safety controls to force a pass.
