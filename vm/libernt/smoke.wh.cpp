// ==WindhawkMod==
// @id              libernt-visible-smoke
// @name            LiberNT visible smoke fixture
// @version         1.0
// @include         go.exe
// ==/WindhawkMod==
#include <windows.h>
#include <windhawk_api.h>
BOOL Wh_ModInit() {
    Wh_Log(L"LiberNT fixture: creating a Win32 window");
    return CreateWindowExW(WS_EX_TOPMOST, L"STATIC",
        L"Windhawk shim | LiberNT smoke fixture", WS_OVERLAPPEDWINDOW | WS_VISIBLE,
        140, 120, 540, 180, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr) != nullptr;
}
