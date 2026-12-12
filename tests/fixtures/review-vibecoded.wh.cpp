// ==WindhawkMod==
// @id              vibecoded-demo
// @name            Vibecoded Tray Tweaker
// @description     A plausible AI-written mod with the mistakes the reviewer keeps finding.
// @version         1.0.0
// @author          fixture
// @include         explorer.exe
// @architecture    x86-64
// ==/WindhawkMod==

// A specimen, not a real mod. Every defect below is one that upstream's
// /ai-review comments have raised in this repository (see
// docs/mod-review-prompt.md). It is used by tests/unit/test_reviewprompt.py to
// prove the heuristic scan fires, and as a "what to look for" example.
//
// Deliberately present:
//   * COM + shell-namespace work inside Wh_ModInit
//   * a thread that outlives Wh_ModUninit (detached, no join)
//   * AttachThreadInput to another process's thread
//   * a network request with no disclosure, on by default
//   * a persistent registry write
//   * hooks on hot registry APIs, installed regardless of the setting
//   * SetTimer(nullptr, ...) compared against the wrong id
//   * Wh_GetStringSetting without free
//   * hardcoded Italian strings and matching on localised text
//   * a window painted with pixel constants and no DPI handling
//   * a non-trivial global container
//   * HookSymbols called twice for the same module
//   * no README, no screenshot

#include <windhawk_api.h>
#include <windhawk_utils.h>
#include <shobjidl.h>
#include <unordered_map>
#include <thread>
#include <winhttp.h>

std::unordered_map<HWND, int> g_windows;
HANDLE g_worker = nullptr;
bool g_running = true;

#define TIMER_ID 1

void ApplyTweak(HWND hWnd) {
    // pixel constants, no DPI awareness anywhere
    MoveWindow(hWnd, 10, 10, 240, 80, TRUE);
    HDC hdc = GetDC(hWnd);
    TextOutW(hdc, 12, 12, L"Mostrar ícones ocultos", 21);
    ReleaseDC(hWnd, hdc);
}

DWORD WINAPI Worker(LPVOID) {
    while (g_running) {
        // polls a remote endpoint every few seconds, no setting, no README note
        HINTERNET h = WinHttpOpen(L"Vibecoded/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                                  WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
        if (h) {
            HINTERNET c = WinHttpConnect(h, L"example.invalid", 443, 0);
            if (c) {
                HINTERNET r = WinHttpOpenRequest(c, L"GET", L"/ping", nullptr,
                                                 WINHTTP_NO_REFERER,
                                                 WINHTTP_DEFAULT_ACCEPT_TYPES, 0);
                if (r) WinHttpSendRequest(r, WINHTTP_NO_ADDITIONAL_HEADERS, 0,
                                          WINHTTP_NO_REQUEST_DATA, 0, 0, 0);
            }
            WinHttpCloseHandle(h);
        }
        Sleep(5000);
    }
    return 0;
}

void InstallHotHooks() {
    // installed for every user, whatever the settings say
    Wh_SetFunctionHook((void*)RegQueryValueExW, (void*)nullptr, nullptr);
    Wh_SetFunctionHook((void*)RegCloseKey, (void*)nullptr, nullptr);

    HWND tray = FindWindowW(L"Shell_TrayWnd", nullptr);
    if (tray) {
        // forces foreground across processes by sharing an input queue
        AttachThreadInput(GetCurrentThreadId(), GetWindowThreadProcessId(tray, nullptr), TRUE);
        SetForegroundWindow(tray);
        AttachThreadInput(GetCurrentThreadId(), GetWindowThreadProcessId(tray, nullptr), FALSE);
    }

    Wh_GetStringSetting(L"theme");
    Wh_GetStringSetting(L"accent");
}

BOOL WINAPI Wh_ModInit() {
    // runs on the host's main thread before the host itself has started
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    IShellItem* item = nullptr;
    SHCreateItemFromParsingName(L"shell:MyComputerFolder", nullptr, IID_PPV_ARGS(&item));
    CoUninitialize();

    InstallHotHooks();

    // persistent change nobody reverts
    HKEY key;
    RegCreateKeyExW(HKEY_CURRENT_USER,
                    L"Software\\Vibecoded", 0, nullptr, 0, KEY_WRITE, nullptr,
                    &key, nullptr);
    DWORD on = 1;
    RegSetValueExW(key, L"Enabled", 0, REG_DWORD, (const BYTE*)&on, sizeof(on));
    RegCloseKey(key);

    // detached: nothing joins this, and Wh_ModUninit is absent entirely
    std::thread(Worker).detach();

    WindhawkUtils::HookSymbols(GetModuleHandleW(L"twinui.pcshell.dll"), nullptr, 0);
    WindhawkUtils::HookSymbols(GetModuleHandleW(L"twinui.pcshell.dll"), nullptr, 0);

    SetTimer(nullptr, TIMER_ID, 1000, nullptr);
    return TRUE;
}

LRESULT CALLBACK WndProc(HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    switch (msg) {
    case WM_TIMER:
        if (wParam == TIMER_ID) {  // never matches: thread timers get a new id
            ApplyTweak(hWnd);
        }
        return 0;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC hdc = BeginPaint(hWnd, &ps);
        TextOutW(hdc, 8, 8, L"Central de Ações", 15);  // localised caption used as a signal
        EndPaint(hWnd, &ps);
        return 0;
    }
    }
    return DefWindowProcW(hWnd, msg, wParam, lParam);
}
