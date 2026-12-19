// ==WindhawkMod==
// @id libernt-seven-frame
// @name LiberNT Seven Frame
// @description Explorer colors and spacing for the LiberNT guest
// @version 0.3
// @author SevenLab
// @include explorer.exe
// @compilerOptions -lcomctl32 -lgdi32
// ==/WindhawkMod==
#include <windows.h>
#include <initializer_list>
#include "arrows.h"
#include <commctrl.h>
static HANDLE stopEvent, thread;
static LRESULT send(HWND h, UINT m, WPARAM w = 0, LPARAM l = 0) {
  DWORD_PTR result = 0;
  SendMessageTimeoutW(h, m, w, l, SMTO_ABORTIFHUNG, 150, &result);
  return result;
}
static BOOL CALLBACK style(HWND h, LPARAM undo) {
  WCHAR c[96];
  GetClassNameW(h, c, 96);
  LPCWSTR tag = L"SevenLab.Frame.v1";
  if (undo ? !GetPropW(h, tag) : !!GetPropW(h, tag))
    return TRUE;
  if (!wcscmp(c, L"SysTreeView32")) {
    send(h, TVM_SETBKCOLOR, 0,
         undo ? GetSysColor(COLOR_WINDOW) : RGB(240, 247, 255));
    send(h, TVM_SETTEXTCOLOR, 0,
         undo ? GetSysColor(COLOR_WINDOWTEXT) : RGB(18, 53, 88));
    send(h, TVM_SETITEMHEIGHT, undo ? -1 : 22);
  } else if (!wcscmp(c, L"SysListView32")) {
    send(h, LVM_SETTEXTCOLOR, 0,
         undo ? GetSysColor(COLOR_WINDOWTEXT) : RGB(20, 51, 80));
  } else if (!wcscmp(c, L"ReBarWindow32")) {
    send(h, RB_SETBKCOLOR, 0,
         undo ? GetSysColor(COLOR_BTNFACE) : RGB(217, 233, 249));
    send(h, RB_SETTEXTCOLOR, 0,
         undo ? GetSysColor(COLOR_BTNTEXT) : RGB(12, 48, 86));
  } else
    return TRUE;
  if (undo)
    RemovePropW(h, tag);
  else
    SetPropW(h, tag, (HANDLE)1);
  InvalidateRect(h, NULL, TRUE);
  return TRUE;
}
static const wchar_t *bandClass = L"Seattle.CommandBar";
static HFONT ui;
static RECT bounds(HWND w, HWND root) {
  RECT r;
  GetWindowRect(w, &r);
  MapWindowPoints(NULL, root, (POINT *)&r, 2);
  return r;
}
static void fit(HWND h, HWND root, int x, int y, int w, int height) {
  RECT r = bounds(h, root);
  if (r.left != x || r.top != y || r.right - x != w || r.bottom - y != height)
    SetWindowPos(h, NULL, x, y, w, height,
                 SWP_NOACTIVATE | SWP_NOZORDER | SWP_ASYNCWINDOWPOS);
}
static LRESULT CALLBACK command(HWND h, UINT m, WPARAM a, LPARAM b) {
  HWND root = GetParent(h);
  RECT r;
  GetClientRect(h, &r);
  int width = r.right;
  if (m == WM_TIMER && a == 74) {
    KillTimer(h, 74);
    InvalidateRect(h, NULL, FALSE);
    return 0;
  }
  if (m == WM_MOUSEMOVE) {
    int part = LOWORD(b) / 30 + 1;
    if ((INT_PTR)GetPropW(h, L"hover") != part) {
      SetPropW(h, L"hover", (HANDLE)(INT_PTR)part);
      TRACKMOUSEEVENT e = {sizeof(e), TME_LEAVE, h, 0};
      TrackMouseEvent(&e);
      InvalidateRect(h, 0, FALSE);
    }
  }
  if (m == WM_MOUSELEAVE) {
    RemovePropW(h, L"hover");
    InvalidateRect(h, 0, FALSE);
  }
  if (m == WM_ERASEBKGND)
    return 1;
  if (m == WM_PAINT) {
    PAINTSTRUCT ps;
    HDC d = BeginPaint(h, &ps);
    SelectObject(d, ui);
    SetBkMode(d, TRANSPARENT);
    SetTextColor(d, RGB(21, 55, 87));
    for (int i = 0; i < 68; i++) {
      int t = i < 36 ? i / 2 : (i - 36) / 2;
      SetDCBrushColor(d, i < 36 ? RGB(183 + t, 217 + t, 245 + t / 2)
                                : RGB(246 - t, 251 - t, 255 - t / 2));
      RECT line = {0, i, width, i + 1};
      FillRect(d, &line, (HBRUSH)GetStockObject(DC_BRUSH));
    }
    for (int y : {36, 67}) {
      SetDCBrushColor(d, RGB(161, 189, 215));
      RECT l = {0, y, width, y + 1};
      FillRect(d, &l, (HBRUSH)GetStockObject(DC_BRUSH));
    }
    auto bitmap = [&](const unsigned *pixels, int stride, int sx, int dx,
                      int dy, int w, int ht) {
      for (int y = 0; y < ht; y++)
        for (int x = 0; x < w; x++) {
          unsigned c = pixels[y * stride + x + sx];
          int alpha = c >> 24;
          if (!alpha)
            continue;
          COLORREF bg = GetPixel(d, x + dx, y + dy);
          auto mix = [&](int front, int back) {
            return (front * alpha + back * (255 - alpha) + 127) / 255;
          };
          SetPixelV(d, dx + x, dy + y,
                    RGB(mix((c >> 16) & 255, GetRValue(bg)),
                        mix((c >> 8) & 255, GetGValue(bg)),
                        mix(c & 255, GetBValue(bg))));
        }
    };
    POINT mouse;
    GetCursorPos(&mouse);
    ScreenToClient(h, &mouse);
    bitmap(res281, 288, 0, 4, 4, 72, 27);
    for (int i = 0; i < 2; i++) {
      int dx = 5 + i * 28;
      bool hot =
          mouse.y >= 4 && mouse.y < 31 && mouse.x >= dx && mouse.x < dx + 25;
      bitmap(hot ? res583 : res582, 75, 25 * i, dx, 5, 25, 25);
    }
    bitmap(res582, 75, 50, 56, 5, 22, 25);
    auto text = [&](int x, int y, LPCWSTR t) {
      TextOutW(d, x, y, t, lstrlenW(t));
    };

    text(12, 45, L"Organize");
    text(110, 45, L"Control Panel");
    text(222, 45, L"Properties");
    if (width > 490)
      text(321, 45, L"Refresh");
    if (width > 570)
      text(width - 89, 45, L"View");
    if (width > 540) {
      RECT q = {width - 169, 6, width - 9, 30};
      FillRect(d, &q, (HBRUSH)GetStockObject(WHITE_BRUSH));
      FrameRect(d, &q, (HBRUSH)GetStockObject(GRAY_BRUSH));
      SetTextColor(d, RGB(95, 117, 142));
      text(width - 160, 11, L"Search…");
      bitmap(res34562, 27, 0, width - 38, 5, 27, 27);
    }
    EndPaint(h, &ps);
    return 0;
  }
  if (m == WM_LBUTTONUP) {
    int x = LOWORD(b), y = HIWORD(b);
    HWND v = FindWindowExW(root, 0, L"SHELLDLL_DefView", 0);
    if (y < 36) {
      int cmd = x < 33                              ? 0xa121
                : x < 62                            ? 0xa122
                : x < 85                            ? 0xa022
                : (width > 540 && x >= width - 169) ? 0xa231
                                                    : 0;
      if (cmd)
        PostMessageW(root, WM_COMMAND, cmd, 0);
    } else if (x < 105 || (width > 570 && x >= width - 105)) {
      HMENU u = CreatePopupMenu();
      if (x < 105) {
        AppendMenuW(u, 0, 0x7021, L"Select all");
        AppendMenuW(u, 0, 0x7022, L"Invert selection");
        AppendMenuW(u, MF_SEPARATOR, 0, 0);
        AppendMenuW(u, 0, 0xa235, L"Navigation pane");
        AppendMenuW(u, 0, 0xa123, L"Folder options");
      } else {
        AppendMenuW(u, 0, 0x7029, L"Large icons");
        AppendMenuW(u, 0, 0x702b, L"List");
        AppendMenuW(u, 0, 0x702c, L"Details");
      }
      POINT pt = {x, 67};
      ClientToScreen(h, &pt);
      int cmd = TrackPopupMenu(u, TPM_RETURNCMD, pt.x, pt.y, 0, h, 0);
      DestroyMenu(u);
      if (cmd)
        PostMessageW(cmd >= 0xa000 ? root : v, WM_COMMAND, cmd, 0);
    } else if (x < 215)
      WinExec("Panel7.exe", SW_SHOW);
    else if (x < 315)
      WinExec("control.exe sysdm.cpl", SW_SHOW);
    else if (x < 395)
      PostMessageW(root, WM_COMMAND, 0xa220, 0);
    return 0;
  }
  return DefWindowProcW(h, m, a, b);
}
static void layout(HWND root, BOOL undo) {
  HWND view = FindWindowExW(root, 0, L"SHELLDLL_DefView", 0),
       h = FindWindowExW(root, 0, bandClass, 0), host = 0, rb = 0;
  for (HWND c = GetWindow(root, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT))
    if ((rb = FindWindowExW(c, 0, REBARCLASSNAMEW, 0))) {
      host = c;
      break;
    }
  if (!host || !view)
    return;
  RECT rc;
  GetClientRect(root, &rc);
  int w = rc.right, bt = rc.bottom;
  if (undo || w < 450 || bt < 215) {
    if (h) {
      DestroyWindow(h);
      SetWindowRgn(host, 0, TRUE);
      send(rb, RB_SHOWBAND, 0, 1);
      send(rb, RB_SHOWBAND, 1, 1);
      PostMessageW(root, WM_SIZE, SIZE_RESTORED, MAKELPARAM(w, bt));
    }
    return;
  }
  if (!h) {
    if (send(rb, RB_GETBANDCOUNT) != 3)
      return;
    h = CreateWindowExW(WS_EX_NOPARENTNOTIFY, bandClass, L"",
                        WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS, 0, 0, w, 68,
                        root, 0, GetModuleHandleW(0), 0);
    if (!h)
      return;
    send(rb, RB_SHOWBAND, 0, 0);
    send(rb, RB_SHOWBAND, 1, 0);
    send(rb, RB_SHOWBAND, 2, 1);
  }
  fit(h, root, 0, 0, w, 68);
  int full = w - (w > 540 ? 176 : 8) - 22;
  fit(host, root, 22, 5, full, 26);

  if ((INT_PTR)GetPropW(h, L"width") != full) {
    HRGN region = CreateRectRgn(62, 0, full, 26);
    if (!SetWindowRgn(host, region, TRUE))
      DeleteObject(region);
    SetPropW(h, L"width", (HANDLE)(INT_PTR)full);
    SetTimer(h, 74, 950, NULL);
    InvalidateRect(h, 0, FALSE);
  }
  if (GetWindow(host, GW_HWNDPREV))
    SetWindowPos(host, HWND_TOP, 0, 0, 0, 0,
                 SWP_NOACTIVATE | SWP_NOSIZE | SWP_NOMOVE | SWP_ASYNCWINDOWPOS);
  HWND status = FindWindowExW(root, 0, STATUSCLASSNAMEW, 0);
  if (status && IsWindowVisible(status))
    bt = bounds(status, root).top;
  int left = 0;
  for (HWND c = GetWindow(root, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) {
    if (c == view || c == host || c == h || !IsWindowVisible(c))
      continue;
    RECT a = bounds(c, root);
    if (a.left <= 4 && a.right < w / 2 && a.bottom > 120) {
      left = 166;
      fit(c, root, 0, 68, left, bt - 68);
    }
  }
  fit(view, root, left, 68, w - left, bt - 68);
}

static BOOL CALLBACK visit(HWND h, LPARAM undo) {
  WCHAR c[96];
  GetClassNameW(h, c, 96);
  if (!wcscmp(c, L"CabinetWClass") || !wcscmp(c, L"ExploreWClass")) {
    EnumChildWindows(h, style, undo);
    if (undo || (!IsIconic(h) && IsWindowVisible(h)))
      layout(h, undo);
  }
  return TRUE;
}
static DWORD WINAPI worker(void *) {
  WNDCLASSW wc = {};
  wc.hInstance = GetModuleHandleW(0);
  wc.lpfnWndProc = command;
  wc.hCursor = LoadCursor(0, IDC_ARROW);
  wc.lpszClassName = bandClass;
  RegisterClassW(&wc);
  ui = CreateFontW(-13, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, L"Segoe UI");
  DWORD last = 0;
  while (MsgWaitForMultipleObjects(1, &stopEvent, FALSE, 150, QS_ALLINPUT) !=
         WAIT_OBJECT_0) {
    MSG msg;
    while (PeekMessageW(&msg, NULL, 0, 0, PM_REMOVE)) {
      TranslateMessage(&msg);
      DispatchMessageW(&msg);
    }
    if (GetTickCount() - last >= 300) {
      EnumWindows(visit, 0);
      last = GetTickCount();
    }
  }
  EnumWindows(visit, 1);
  UnregisterClassW(bandClass, wc.hInstance);
  DeleteObject(ui);
  return 0;
}
BOOL Wh_ModInit() {
  stopEvent = CreateEventW(NULL, TRUE, FALSE, NULL);
  if (!stopEvent)
    return FALSE;
  thread = CreateThread(NULL, 0, worker, NULL, 0, NULL);
  return thread != NULL;
}
void Wh_ModUninit() {
  SetEvent(stopEvent);
  WaitForSingleObject(thread, INFINITE);
  CloseHandle(thread);
  CloseHandle(stopEvent);
}
#ifdef SEVEN_GUEST
int main() {
  if (GetFileAttributesW(L"X:\\Windows\\SevenFrame.exe") ==
      INVALID_FILE_ATTRIBUTES)
    return 1;
  if (!Wh_ModInit())
    return 2;
  while (!(GetAsyncKeyState(VK_F12) & 0x8000))
    Sleep(120);
  Wh_ModUninit();
  return 0;
}
#endif
