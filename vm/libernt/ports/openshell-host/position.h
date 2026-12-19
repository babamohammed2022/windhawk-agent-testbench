typedef struct {
  HWND orb, bar;
  RECT button, tray, screen;
  DWORD edge;
} Placement;
static LRESULT CALLBACK place(int code, WPARAM a, LPARAM b) {
  static int done = 0;
  CWPRETSTRUCT *v = (CWPRETSTRUCT *)b;
  if (code >= 0 && !done &&
      (v->message == WM_CREATE || v->message == WM_WINDOWPOSCHANGED)) {
    WCHAR cls[140] = {0};
    GetClassNameW(v->hwnd, cls, 140);
    if (!wcscmp(cls, L"OpenShell.CMenuContainer")) {
      done = 1;
      Placement x = {NULL,
                     FindWindowW(L"RetroBar.LiberNT", NULL),
                     {0, 738, 55, 768},
                     {0, 738, 1024, 768},
                     {0, 0, 1024, 768},
                     3};
      x.screen.right = x.tray.right = GetSystemMetrics(0);
      x.screen.bottom = x.tray.bottom = x.button.bottom = GetSystemMetrics(1);
      x.tray.top = x.button.top = x.screen.bottom - 30;
      SendMessageW(v->hwnd,
                   RegisterWindowMessageW(L"OpenShellMenu.StartMenuMsg"), 0,
                   (LPARAM)&x);
      logp("Bottom placement sent");
    }
  }
  return CallNextHookEx(NULL, code, a, b);
}
