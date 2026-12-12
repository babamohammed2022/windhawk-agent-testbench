// ==WindhawkMod==
// @id              leaks-demo
// @name            Leaky Tray Painter
// @description     A specimen whose only defects are resource leaks.
// @version         1.0.0
// @author          fixture
// @include         explorer.exe
// @architecture    x86-64
// ==/WindhawkMod==

#include <windhawk_api.h>
#include <shobjidl.h>

void PaintTray(HWND hWnd) {
    HDC hdc = GetDC(hWnd);
    HPEN pen = CreatePen(PS_SOLID, 1, RGB(0, 120, 255));
    HFONT font = CreateFontW(16, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                             DEFAULT_CHARSET, OUT_DEFAULT_PRECIS,
                             CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
                             DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    HBRUSH brush = CreateSolidBrush(RGB(255, 255, 255));
    HGDIOBJ oldPen = SelectObject(hdc, pen);
    HGDIOBJ oldFont = SelectObject(hdc, font);
    Rectangle(hdc, 0, 0, 40, 20);
    SelectObject(hdc, oldPen);
    SelectObject(hdc, oldFont);
    // nothing deletes the pen, the font, the brush or releases the DC
}

void ProbeShell() {
    IShellItem* item = nullptr;
    SHCreateItemFromParsingName(L"shell:MyComputerFolder", nullptr,
                                IID_PPV_ARGS(&item));
    if (item) {
        // uses the item and returns without Release()
    }
}

void SnapshotProcesses() {
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot == INVALID_HANDLE_VALUE) {
        return;
    }
    PROCESSENTRY32W entry = {sizeof(entry)};
    if (!Process32FirstW(snapshot, &entry)) {
        return;  // early return: the snapshot handle is never closed
    }
    PROCESSENTRY32W next = {sizeof(next)};
    while (Process32NextW(snapshot, &next)) {
    }
    // the handle is never closed on the success path either
}

void StartRepaint() {
    HANDLE thread = CreateThread(nullptr, 0, nullptr, nullptr, 0, nullptr);
    (void)thread;
    // neither joined nor closed
}
