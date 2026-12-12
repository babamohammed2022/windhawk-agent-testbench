// ==WindhawkMod==
// @id              crash-hang-demo
// @name            Shell Staller
// @description     A specimen that can crash or freeze explorer.exe.
// @version         1.0.0
// @author          fixture
// @include         explorer.exe
// @architecture    x86-64
// ==/WindhawkMod==

#include <windhawk_api.h>
#include <windhawk_utils.h>

using CreateProcessW_t = decltype(&CreateProcessW);
CreateProcessW_t CreateProcessW_Original;

// 1. a hook that calls the API it hooks: infinite recursion inside Explorer
BOOL WINAPI CreateProcessW_Hook(LPCWSTR app, LPWSTR cmd, LPSECURITY_ATTRIBUTES pa,
                                LPSECURITY_ATTRIBUTES ta, BOOL inherit, DWORD flags,
                                LPVOID env, LPCWSTR dir, LPSTARTUPINFOW si,
                                LPPROCESS_INFORMATION pi) {
    CreateProcessW((LPWSTR)app, cmd, pa, ta, inherit, flags, env, dir, si, pi);
    return TRUE;
}

// 2. blocks the host's UI thread forever, then sends synchronously
void WaitForTray() {
    HANDLE ready = CreateEventW(nullptr, TRUE, FALSE, L"tray-ready");
    ::WaitForSingleObject(ready, INFINITE);
    HWND tray = FindWindowW(L"Shell_TrayWnd", nullptr);
    ::SendMessageTimeoutW(tray, WM_NULL, 0, 0, 0, 5000, nullptr);
}

// 3. null handle dereferenced without a check
void TalkToTaskbar() {
    HWND bar = FindWindowW(L"Shell_TrayWnd", nullptr);
    SendMessageW(bar, WM_APP + 1, 0, 0);
}

// 4. fixed buffer, unbounded copy
void ReadCaption(HWND hWnd) {
    WCHAR text[64];
    GetWindowTextW(hWnd, text, 64);
    lstrcpyW(text, L"x");
}

// 5. kills the process that hosts the mod
void BailOut(DWORD pid) {
    HANDLE process = OpenProcess(PROCESS_TERMINATE, FALSE, pid);
    TerminateProcess(process, 0);
}

// 6. re-entrancy while user32 locks may be held
void NudgeWindow(HWND hWnd) {
    LONG style = GetWindowLongPtrW(hWnd, GWL_STYLE);
    SetWindowLongPtrW(hWnd, GWL_STYLE, style | WS_VISIBLE);
}

BOOL WINAPI Wh_ModInit() {
    WindhawkUtils::SetFunctionHook(CreateProcessW, CreateProcessW_Hook,
                                   &CreateProcessW_Original);
    return TRUE;
}
