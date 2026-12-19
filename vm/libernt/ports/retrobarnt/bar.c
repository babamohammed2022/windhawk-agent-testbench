// RetroBar LiberNT target, Win32 rendering backend, live X: only
#include "glass.c"
#include "theme.h"
#include <windowsx.h>
static HWND seen[64], chosen;
static int ns;
static HWND bar, tray, apps[64];
static int n, W, H, bw, hover = -1, down;
static RECT old;
static HFONT font;
static HICON icons[5];
static HANDLE menu;
#include "actions.h"
static char *paths[] = {"explorer.exe", "notepad.exe", "calc.exe",
                        "control.exe ncpa.cpl", "sndvol32.exe"};
static BOOL CALLBACK collect(HWND h, LPARAM p) {
  char c[128];
  GetClassNameA(h, c, 128);
  if (h == bar || h == tray || !IsWindowVisible(h) ||
      !GetWindowTextLengthW(h) ||
      GetWindowLongPtr(h, GWL_EXSTYLE) & WS_EX_TOOLWINDOW ||
      GetWindow(h, GW_OWNER) || !strcmp(c, "Progman") ||
      !strcmp(c, "WorkerW") || strstr(c, "Windhawk") || strstr(c, "OpenShell"))
    return 1;
  seen[ns++] = h;
  return ns < 64;
}
static COLORREF blend(unsigned c, COLORREF base) {
  int a = c >> 24;
  return RGB((((c >> 16) & 255) * a + GetRValue(base) * (255 - a)) / 255,
             (((c >> 8) & 255) * a + GetGValue(base) * (255 - a)) / 255,
             ((c & 255) * a + GetBValue(base) * (255 - a)) / 255);
}
static void line(HDC d, int x, int y, int w, int h, COLORREF c) {
  RECT r = {x, y, x + w, y + h};
  SetDCBrushColor(d, c);
  FillRect(d, &r, GetStockObject(DC_BRUSH));
}
static void ico(HDC d, HICON h, int x) {
  if (h)
    DrawIconEx(d, x, 12, h, 16, 16, 0, NULL, DI_NORMAL);
}
static void draw(HDC d) {
  SelectObject(d, font);
  SetTextColor(d, 0xffffff);
  SetBkMode(d, TRANSPARENT);
  COLORREF row[30];
  for (int i = 0; i < BH; i++) {
    row[i] = blend(TaskbarBackground[i], RGB(15, 32, 42));
    line(d, 0, i + 5, W, 1, row[i]);
  }
  line(d, 0, 5, W, 1, 0x464646);
  line(d, 0, 6, W, 1, 0x999999);
  line(d, 0, 34, W, 1, 0);
  int state = down ? 2 : hover == 0;
  for (int y = 0; y < 35; y++)
    for (int x = 0; x < 60; x++) {
      unsigned c = orb[(state * 35 + y) * 60 + x];
      if (c >> 24)
        SetPixelV(d, x, y, blend(c, y < 5 ? 0 : row[y - 5]));
    }
  for (int i = 0; i < 5; i++) {
    int x = i < 3 ? 66 + 25 * i : W - 99 + 21 * (i - 3);
    if (hover >= x - 3 && hover < x + 19)
      line(d, x - 3, 9, 22, 22, RGB(66, 93, 124));
    ico(d, icons[i], x);
  }
  line(d, 143, 10, 1, 20, 0x777777);
  line(d, W - 114, 6, 1, 28, 0x777777);
  for (int j = 0; j < n; j++) {
    int x = 151 + bw * j;
    HWND h = apps[j];
    const unsigned *g = h == GetForegroundWindow() ? TaskButtonBackgroundActive
                        : (hover >= x && hover < x + bw)
                            ? TaskButtonBackgroundHover
                            : TaskButtonBackground;
    for (int i = 0; i < 26; i++)
      line(d, x, i + 7, bw - 2, 1, blend(g[i], row[i + 2]));
    RECT r = {x, 7, x + bw - 2, 33};
    SetDCBrushColor(d, h == GetForegroundWindow() ? RGB(155, 204, 239)
                                                  : RGB(110, 119, 128));
    FrameRect(d, &r, GetStockObject(DC_BRUSH));
    if (h == GetForegroundWindow())
      line(d, x + 2, 30, bw - 6, 2, RGB(70, 157, 219));
    WCHAR t[256] = {0};
    GetWindowTextW(h, t, 256);
    DWORD_PTR ic = 0;
    SendMessageTimeoutW(h, WM_GETICON, ICON_SMALL, 0, SMTO_ABORTIFHUNG, 20,
                        &ic);
    if (!ic)
      ic = GetClassLongPtr(h, GCLP_HICONSM);
    ico(d, ic ? (HICON)ic : LoadIcon(NULL, IDI_APPLICATION), x + 5);
    r.left += 26;
    r.right -= 4;
    DrawTextW(d, t, -1, &r,
              DT_SINGLELINE | DT_VCENTER | DT_END_ELLIPSIS | DT_NOPREFIX);
  }
  WCHAR time[32];
  GetTimeFormatW(LOCALE_USER_DEFAULT, 0, NULL, L"HH:mm", time, 32);
  RECT r = {W - 58, 6, W - 2, 34};
  DrawTextW(d, time, -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
}
static void start() {
  if (bench) {
    PostMessageW(tray, WM_SYSCOMMAND, SC_TASKLIST, 0);
    return;
  }
  if (menu && WaitForSingleObject(menu, 0) == WAIT_TIMEOUT)
    return;
  if (menu)
    CloseHandle(menu);
  menu = NULL;
  STARTUPINFOA s = {sizeof(s)};
  PROCESS_INFORMATION p = {0};
  if (CreateProcessA("X:\\Windows\\osprobe.exe", 0, 0, 0, 0, 0, 0, 0, &s, &p)) {
    menu = p.hProcess;
    CloseHandle(p.hThread);
  }
}
static LRESULT CALLBACK proc(HWND h, UINT m, WPARAM a, LPARAM b) {
  int x = GET_X_LPARAM(b);
  switch (m) {
  case WM_ERASEBKGND:
    return 1;
  case WM_PAINT: {
    PAINTSTRUCT p;
    HDC dc = BeginPaint(h, &p), d = CreateCompatibleDC(dc);
    HBITMAP bm = CreateCompatibleBitmap(dc, W, 35);
    HGDIOBJ prev = SelectObject(d, bm);
    draw(d);
    BitBlt(dc, 0, 0, W, 35, d, 0, 0, SRCCOPY);
    SelectObject(d, prev);
    DeleteObject(bm);
    DeleteDC(d);
    EndPaint(h, &p);
    return 0;
  }
  case WM_TIMER: {
    if (GetCapture() == h)
      return 0;
    ns = 0;
    EnumWindows(collect, 0);
    int kept = 0;
    for (int i = 0; i < n; i++)
      for (int j = 0; j < ns; j++)
        if (apps[i] == seen[j]) {
          apps[kept++] = apps[i];
          seen[j] = 0;
          break;
        }
    n = kept;
    for (int j = 0; j < ns; j++)
      if (seen[j])
        apps[n++] = seen[j];
    bw = min(166, (W - 270) / max(n, 1));
    POINT p;
    GetCursorPos(&p);
    hover = p.y >= H - 35 ? (p.x < 60 ? 0 : p.x) : -1;
    if (IsWindowVisible(tray))
      ShowWindowAsync(tray, SW_HIDE);
    InvalidateRect(h, 0, FALSE);
    return 0;
  }
  case WM_MOUSEACTIVATE:
    return MA_NOACTIVATE;
  case WM_LBUTTONDOWN:
    chosen =
        (x >= 151 && bw > 0 && x < 151 + n * bw) ? apps[(x - 151) / bw] : 0;
    down = x < 60;
    SetCapture(h);
    InvalidateRect(h, 0, FALSE);
    return 0;
  case WM_LBUTTONUP:
    ReleaseCapture();
    down = 0;
    if (x < 0 || x >= W || GET_Y_LPARAM(b) < 0 || GET_Y_LPARAM(b) >= 35)
      return 0;
    if (x < 60)
      start();
    else if (x < 139)
      WinExec(paths[(x - 60) / 27], SW_SHOW);
    else if (x >= W - 58)
      WinExec("time7.exe", SW_SHOW);
    else if (x >= W - 105)
      WinExec(paths[x < W - 81 ? 3 : 4], SW_SHOW);
    else if (x >= 151 && x < 151 + n * bw) {
      HWND w = chosen;
      if (!IsWindow(w))
        return 0;
      if (GetForegroundWindow() == w && !IsIconic(w))
        PostMessageW(w, WM_SYSCOMMAND, SC_MINIMIZE, 0);
      else {
        if (IsIconic(w))
          SendMessageTimeoutW(w, WM_SYSCOMMAND, SC_RESTORE, 0, SMTO_ABORTIFHUNG,
                              200, NULL);
        BringWindowToTop(w);
        SetForegroundWindow(w);
        SetWindowPos(w, HWND_TOP, 0, 0, 0, 0,
                     SWP_NOMOVE | SWP_NOSIZE | SWP_ASYNCWINDOWPOS);
      }
    }
    return 0;
  case WM_RBUTTONUP:
    context(h, x);
    return 0;
  case WM_MBUTTONUP: {
    HWND w = taskAt(x);
    if (w)
      PostMessageW(w, WM_SYSCOMMAND, SC_CLOSE, 0);
    return 0;
  }
  case WM_CANCELMODE:
  case WM_CAPTURECHANGED:
    down = 0;
    return 0;
  case WM_HOTKEY:
    if (a == 1)
      start();
    else if (a == 3)
      desktop();
    else
      DestroyWindow(h);
    return 0;
  case WM_DESTROY:
    if (nh)
      desktop();
    if (wasVisible)
      ShowWindowAsync(tray, SW_SHOW);
    if (!bench)
      clean(1);
    SystemParametersInfoA(SPI_SETWORKAREA, 0, &old, 0);
    PostQuitMessage(0);
    return 0;
  }
  return DefWindowProcA(h, m, a, b);
}
int main(int argc, char **argv) {
  if (GetFileAttributesA("X:\\Windows\\RetroBarNT.exe") ==
      INVALID_FILE_ATTRIBUTES)
    return 2;
  bench = argc == 2 && !strcmp(argv[1], "--bench");
  if ((!bench && GetFileAttributesA("X:\\OS\\StartMenuDLL.dll") ==
                     INVALID_FILE_ATTRIBUTES) ||
      FindWindowA("RetroBar.LiberNT", 0))
    return 1;
  SetCurrentDirectoryA("X:\\Windows");
  if (!bench) {
    light();
    scheme(1);
    reg(2);
    clean(0);
  }
  W = GetSystemMetrics(0);
  H = GetSystemMetrics(1);
  tray = FindWindowA("Shell_TrayWnd", 0);
  wasVisible = IsWindowVisible(tray);
  SystemParametersInfoA(SPI_GETWORKAREA, 0, &old, 0);
  WNDCLASSA c = {0};
  c.hInstance = GetModuleHandle(0);
  c.lpfnWndProc = proc;
  c.lpszClassName = "RetroBar.LiberNT";
  c.hCursor = LoadCursor(0, IDC_ARROW);
  RegisterClassA(&c);
  font = CreateFontA(-12, 0, 0, 0, 400, 0, 0, 0, DEFAULT_CHARSET, 0, 0, 4, 0,
                     "Segoe UI");
  for (int i = 0; i < 5; i++) {
    char file[180];
    sprintf(file, "X:\\Windows\\%s%s", i ? "system32\\" : "",
            i == 3 ? "ncpa.cpl" : paths[i]);
    ExtractIconExA(file, 0, NULL, &icons[i], 1);
    if (!icons[i])
      ExtractIconExA("shell32.dll", i == 3 ? 17 : 138, NULL, &icons[i], 1);
  }
  bar = CreateWindowExA(WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_NOACTIVATE,
                        c.lpszClassName, "RetroBar - Vista Aero", WS_POPUP, 0,
                        H - 35, W, 35, 0, 0, c.hInstance, 0);
  if (!bar)
    return 2;
  HRGN r = CreateRectRgn(0, 5, W, 35);
  for (int y = 0; y < 5; y++)
    for (int x = 0; x < 60; x++)
      if (orb[y * 60 + x] >> 24 > 70) {
        HRGN q = CreateRectRgn(x, y, x + 1, y + 1);
        CombineRgn(r, r, q, RGN_OR);
        DeleteObject(q);
      }
  SetWindowRgn(bar, r, 0);
  ShowWindow(bar, SW_SHOWNOACTIVATE);
  RECT work = {0, 0, W, H - BH};
  SystemParametersInfoA(SPI_SETWORKAREA, 0, &work, 0);
  SetTimer(bar, 1, 350, NULL);
  RegisterHotKey(bar, 1, 0, VK_F11);
  RegisterHotKey(bar, 2, MOD_CONTROL, VK_F9);
  RegisterHotKey(bar, 3, MOD_CONTROL, VK_F10);
  if (!bench)
    WinExec("mod.exe", SW_HIDE);
  MSG msg;
  while (GetMessage(&msg, 0, 0, 0) > 0) {
    TranslateMessage(&msg);
    DispatchMessage(&msg);
  }
  return 0;
}
