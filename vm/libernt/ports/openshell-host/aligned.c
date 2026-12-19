#include <windows.h>
#include <stdio.h>
void logp(const char *s) {
  FILE *f = fopen("X:\\oslog.txt", "a");
  if (f) {
    fprintf(f, "%s\n", s);
    fclose(f);
  }
}
#include "detailed.h"
#include "position.h"
int main() {
  SetUnhandledExceptionFilter(fail);
  logp("Start");
  SetCurrentDirectoryA("X:\\OS");
  OleInitialize(NULL);
  HMODULE h = LoadLibraryA("X:\\OS\\StartMenuDLL.dll");
  if (!h) {
    logp("DLL failed");
    return 1;
  }
  logp("Open-Shell DLL OK");
  void (*init)(BOOL) = (void *)GetProcAddress(h, "?InitManagers@@YAX_N@Z");
  HWND (*toggle)(int, BOOL) =
      (void *)GetProcAddress(h, "?ToggleStartMenu@@YAPEAUHWND__@@H_N@Z");
  void (*update)() = (void *)GetProcAddress(h, "?DllUpdateSettings@@YAXXZ");
  void (*wait)() = (void *)GetProcAddress(h, "?WaitDllInitThread@@YAXXZ");
  HWND (*find)(DWORD) =
      (void *)GetProcAddress(h, "?FindTaskBar@@YAPEAUHWND__@@K@Z");
  if (!init || !toggle || !update || !wait || !find) {
    logp("Exports missing");
    return 3;
  }
  wait();
  logp("Init thread OK");
  update();
  logp("Settings OK");
  DWORD pid = 0;
  GetWindowThreadProcessId(FindWindowA("Progman", NULL), &pid);
  logp(find(pid) ? "Taskbar found" : "Taskbar not found");
  init(1);
  logp("Managers OK");
  HHOOK hook =
      SetWindowsHookExW(WH_CALLWNDPROCRET, place, NULL, GetCurrentThreadId());
  HWND m = toggle(-1, 0);
  if (hook)
    UnhookWindowsHookEx(hook);
  logp(m ? "Menu HWND returned" : "ToggleStartMenu NULL");
  if (m) {
    RECT r = {};
    GetWindowRect(m, &r);
    char txt[150];
    sprintf(txt, "rect %ld,%ld %ld,%ld visible=%d", r.left, r.top, r.right,
            r.bottom, IsWindowVisible(m));
    logp(txt);
    int width = r.right - r.left, height = r.bottom - r.top;
    if (height < 100 || height > 710)
      height = 510;
    if (width < 100 || width > 940)
      width = 430;
    SetWindowRgn(m, NULL, FALSE);
    SetWindowPos(m, HWND_TOPMOST, 2, GetSystemMetrics(1) - 30 - height, width,
                 height, SWP_SHOWWINDOW);
    ShowWindow(m, SW_SHOW);
    SetForegroundWindow(m);
    RedrawWindow(m, 0, 0, RDW_INVALIDATE | RDW_ALLCHILDREN | RDW_UPDATENOW);
    SetTimer(m, 6789, 700, NULL);
  }
  MSG msg;
  while (IsWindow(m) && GetMessage(&msg, 0, 0, 0)) {
    if (msg.message == WM_TIMER && msg.wParam == 6789) {
      RECT r = {};
      GetWindowRect(m, &r);
      if (r.top < 0 || r.bottom > 766 || r.left < 0 || r.left > 620)
        SetWindowPos(m, HWND_TOPMOST, 1,
                     GetSystemMetrics(1) - 30 - (r.bottom - r.top), 0, 0,
                     SWP_NOSIZE | SWP_SHOWWINDOW);
      continue;
    }
    TranslateMessage(&msg);
    DispatchMessage(&msg);
  }
  logp("End");
  return 0;
}
