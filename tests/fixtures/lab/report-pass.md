<!-- Fixture: a real report.md published by babamohammed2022/windhawk-ai-lab on
     branch ci-results (latest/report.md, commit 26c7b3c on ci-results, fetched 2026-12-12).
     Kept verbatim except for this comment; do not "fix" its wording. -->
# Windhawk AI Testbench Report — `win7-style-task-manager-restorer` (`v1.0.0`)

- **Status:** ✅ `PASS (3 assertions, 0 crashes)`
- **Timestamp (UTC):** `2026-12-11T14:08:25.119999Z`
- **OS & Screen:** `Microsoft Windows [Version 10.0.26100.33828]` (`1024x768`)
- **Mod Source:** `mods/active_mod.wh.cpp`
- **Screenshots Captured:** `01-before-mod.png`, `02-mod-active.png`, `taskmgr-launchtm.png`, `taskmgr-powershell.png`, `taskmgr-cmd.png`, `99-after-unload.png`

## Assertions
```json
[
  {
    "name": "taskmgr-launchtm",
    "expect": "mod executable running with a visible window",
    "ok": true,
    "skipped": false,
    "processes": [
      {
        "ProcessId": 8624,
        "ParentProcessId": 5160,
        "ExecutablePath": "C:\\ProgramData\\Windhawk\\Engine\\ModsWritable\\mod-storage\\local@win7-style-task-manager-restorer\\taskmgr.exe"
      }
    ],
    "classic_processes": [
      {
        "ProcessId": 8624,
        "ParentProcessId": 5160,
        "ExecutablePath": "C:\\ProgramData\\Windhawk\\Engine\\ModsWritable\\mod-storage\\local@win7-style-task-manager-restorer\\taskmgr.exe"
      }
    ],
    "classic_windows": [
      {
        "class": "#32770",
        "pid": 8624,
        "rect": [
          10,
          10,
          422,
          470
        ],
        "title": "Windows Task Manager"
      }
    ],
    "scope": "Windows Server hosted runner; not a Win10 shortcut or UAC test",
    "launcher_exit": 0,
    "launcher_stdout": "",
    "launcher_stderr": "",
    "step": 0
  },
  {
    "name": "taskmgr-powershell",
    "expect": "mod executable running with a visible window",
    "ok": true,
    "skipped": false,
    "processes": [
      {
        "ProcessId": 5756,
        "ParentProcessId": 6440,
        "ExecutablePath": "C:\\ProgramData\\Windhawk\\Engine\\ModsWritable\\mod-storage\\local@win7-style-task-manager-restorer\\taskmgr.exe"
      }
    ],
    "classic_processes": [
      {
        "ProcessId": 5756,
        "ParentProcessId": 6440,
        "ExecutablePath": "C:\\ProgramData\\Windhawk\\Engine\\ModsWritable\\mod-storage\\local@win7-style-task-manager-restorer\\taskmgr.exe"
      }
    ],
    "classic_windows": [
      {
        "class": "#32770",
        "pid": 5756,
        "rect": [
          10,
          10,
          422,
          470
        ],
        "title": "Windows Task Manager"
      }
    ],
    "scope": "Windows Server hosted runner; not a Win10 shortcut or UAC test",
    "launcher_exit": 0,
    "launcher_stdout": "",
    "launcher_stderr": "",
    "step": 1
  },
  {
    "name": "taskmgr-cmd",
    "expect": "mod executable running with a visible window",
    "ok": true,
    "skipped": false,
    "processes": [
      {
        "ProcessId": 8616,
        "ParentProcessId": 6148,
        "ExecutablePath": "C:\\ProgramData\\Windhawk\\Engine\\ModsWritable\\mod-storage\\local@win7-style-task-manager-restorer\\taskmgr.exe"
      }
    ],
    "classic_processes": [
      {
        "ProcessId": 8616,
        "ParentProcessId": 6148,
        "ExecutablePath": "C:\\ProgramData\\Windhawk\\Engine\\ModsWritable\\mod-storage\\local@win7-style-task-manager-restorer\\taskmgr.exe"
      }
    ],
    "classic_windows": [
      {
        "class": "#32770",
        "pid": 8616,
        "rect": [
          10,
          10,
          422,
          470
        ],
        "title": "Windows Task Manager"
      }
    ],
    "scope": "Windows Server hosted runner; not a Win10 shortcut or UAC test",
    "step": 2
  }
]
```

## explorer.exe Processes Across the Run
```json
[
  {
    "stage": "before-warmup",
    "pids": [
      7892
    ],
    "cmd": [
      "explorer.exe"
    ]
  },
  {
    "stage": "after-warmup",
    "pids": [
      7892
    ],
    "cmd": [
      "explorer.exe"
    ]
  }
]
```

## Every Window Whose Class Starts with the Mod's Prefixes
```json
[]
```

## Is the Mod Inside Explorer? (injection, not behaviour)
```json
{
  "target_pid": 7892,
  "tool_mod_pids": [],
  "windhawk_dll": [
    "C:\\Program Files\\Windhawk\\Engine\\2.0.0\\64\\windhawk.dll"
  ],
  "mod_dll_loaded": true
}
```

## Mod Windows After the Scenario
```json
[]
```

## Taskbar Windows (`Shell_TrayWnd`) Telemetry
- **Before mod:** `[{"hwnd": "0x300c8", "class": "Shell_TrayWnd", "pid": 7064, "visible": true, "rect": [0, 720, 1024, 768], "size": [1024, 48]}]`
- **While mod active:** `[{"hwnd": "0x20154", "class": "Shell_TrayWnd", "pid": 7892, "visible": true, "rect": [0, 720, 1024, 768], "size": [1024, 48]}]`
- **After mod unload:** `[{"hwnd": "0x20154", "class": "Shell_TrayWnd", "pid": 7892, "visible": true, "rect": [0, 720, 1024, 768], "size": [1024, 48]}]`

## Compiler Warnings
```text
(0 warnings)
```

## Windows Application Crash Check (Event IDs 1000/1001/1002)
```text
No application crashes or hangs detected during the session.
```

## Engine Log Summary
```json
{
  "mod_loaded": false,
  "hooks_applied": false,
  "symbols_found": false,
  "errors": [],
  "characters": 122
}
```

## Engine Log (raw)
```text
[DBGCAPTURE] Listening for OutputDebugString / Wh_Log...
[DBGCAPTURE] self-pid=1440 session=2
[DBGCAPTURE] self-test done


===== after unload =====
[DBGCAPTURE] Listening for OutputDebugString / Wh_Log...
[DBGCAPTURE] self-pid=1440 session=2
[DBGCAPTURE] self-test done

```

## `Wh_Log` / `OutputDebugString` Tail (last 120 lines)
```text
[DBGCAPTURE] Listening for OutputDebugString / Wh_Log...
[DBGCAPTURE] self-pid=1440 session=2
[DBGCAPTURE] self-test done
```
