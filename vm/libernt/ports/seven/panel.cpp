#define UNICODE
#include <windows.h>
#include <shellapi.h>
#include <commctrl.h>
#include <shlwapi.h>
struct Item {
  LPCWSTR title, sub, cmd, alt;
  HICON icon;
  HWND button;
};
Item items[] = {
    {L"Sistema e sicurezza", L"Sistema   ·   Opzioni risparmio energia",
     L"sysdm.cpl", L"powercfg.cpl"},
    {L"Account utente", L"Gestisci gli utenti del computer", L"usrmgr.cpl", 0},
    {L"Rete e Internet", L"Connessioni di rete   ·   Opzioni Internet",
     L"ncpa.cpl", L"inetcpl.cpl"},
    {L"Aspetto e personalizzazione", L"Schermo e impostazioni del desktop",
     L"desk.cpl", 0},
    {L"Hardware e suoni", L"Audio   ·   Mouse", L"mmsys.cpl", L"main.cpl"},
    {L"Orologio e area geografica", L"Data e ora   ·   Opzioni internazionali",
     L"timedate.cpl", L"intl.cpl"},
    {L"Programmi", L"Installa o rimuovi programmi", L"appwiz.cpl", 0},
    {L"Accessibilità", L"Opzioni di accessibilità", L"access.cpl", 0}};
HFONT normal, title, heading;
HWND search, all;
int hot = -1;
bool iconsOnly;
void launch(HWND h, LPCWSTR file) {
  if ((INT_PTR)ShellExecute(h, L"open", L"control.exe", file, NULL,
                            SW_SHOWNORMAL) <= 32)
    MessageBox(h, L"Impossibile aprire l'applet.", L"Pannello di controllo",
               MB_ICONWARNING);
}
void layout(HWND h) {
  RECT rc;
  GetClientRect(h, &rc);
  int w = rc.right;
  MoveWindow(search, w - 219, 7, 202, 24, TRUE);
  MoveWindow(all, w - 182, 54, 163, 24, TRUE);
  WCHAR filter[128];
  GetWindowText(search, filter, 128);
  int j = 0;
  for (auto &i : items) {
    bool show = !*filter || StrStrIW(i.title, filter) ||
                StrStrIW(i.sub, filter) || StrStrIW(i.cmd, filter);
    ShowWindow(i.button, show ? SW_SHOWNA : SW_HIDE);
    if (show) {
      int width = (w - 56) / 2;
      MoveWindow(i.button, 22 + (j % 2) * (width + 12), 96 + j / 2 * 80, width,
                 74, TRUE);
      j++;
    }
  }
  InvalidateRect(h, 0, TRUE);
}
LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
  switch (m) {
  case WM_CREATE: {
    auto font = [](int px) {
      return CreateFont(-px, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, L"Segoe UI");
    };
    normal = font(13);
    title = font(17);
    heading = font(20);
    search = CreateWindowEx(WS_EX_CLIENTEDGE, L"Edit", 0,
                            WS_CHILD | WS_VISIBLE | WS_TABSTOP | ES_AUTOHSCROLL,
                            0, 0, 0, 0, h, (HMENU)10, 0, 0);
    SendMessage(search, WM_SETFONT, (WPARAM)normal, 0);
    SendMessage(search, EM_SETCUEBANNER, TRUE, (LPARAM)L"Cerca nel pannello");
    all = CreateWindow(L"BUTTON", L"Tutte le impostazioni",
                       WS_CHILD | WS_VISIBLE | WS_TABSTOP, 0, 0, 0, 0, h,
                       (HMENU)11, 0, 0);
    SendMessage(all, WM_SETFONT, (WPARAM)normal, 0);
    for (int j = 0; j < 8; j++) {
      auto &i = items[j];
      WCHAR path[300];
      wsprintf(path, L"X:\\Windows\\system32\\%s", i.cmd);
      ExtractIconEx(path, 0, &i.icon, NULL, 1);
      if (!i.icon)
        ExtractIconEx(L"shell32.dll", (int[]){15, 43, 17, 35, 8, 19, 20, 21}[j],
                      &i.icon, 0, 1);
      i.button =
          CreateWindow(L"BUTTON", i.title, BS_OWNERDRAW | WS_TABSTOP | WS_CHILD,
                       0, 0, 0, 0, h, (HMENU)(INT_PTR)(100 + j), 0, 0);
    }
    SetTimer(h, 1, 120, 0);
    return 0;
  }
  case WM_GETMINMAXINFO:
    ((MINMAXINFO *)l)->ptMinTrackSize = {758, 485};
    return 0;
  case WM_SIZE:
    if (search)
      layout(h);
    return 0;
  case WM_TIMER: {
    POINT p;
    GetCursorPos(&p);
    HWND hit = WindowFromPoint(p);
    int next = -1;
    for (int j = 0; j < 8; j++)
      if (hit == items[j].button)
        next = j;
    if (hot != next) {
      int old = hot;
      hot = next;
      if (old >= 0)
        InvalidateRect(items[old].button, 0, FALSE);
      if (hot >= 0)
        InvalidateRect(items[hot].button, 0, FALSE);
    }
    return 0;
  }
  case WM_PAINT: {
    PAINTSTRUCT ps;
    auto d = BeginPaint(h, &ps);
    RECT r;
    GetClientRect(h, &r);
    SetBkMode(d, TRANSPARENT);
    SelectObject(d, normal);
    for (int i = 0; i < 40; i++) {
      RECT t = {0, i, r.right, i + 1};
      SetDCBrushColor(d, RGB(190 + i, 218 + i / 2, 241 + i / 3));
      FillRect(d, &t, (HBRUSH)GetStockObject(DC_BRUSH));
    }
    RECT path = {16, 7, r.right - 229, 31};
    FillRect(d, &path, (HBRUSH)GetStockObject(WHITE_BRUSH));
    FrameRect(d, &path, (HBRUSH)GetStockObject(GRAY_BRUSH));
    SetTextColor(d, RGB(20, 62, 111));
    TextOut(d, 27, 11, L"Pannello di controllo  >  Categoria",
            lstrlen(L"Pannello di controllo  >  Categoria"));
    SelectObject(d, heading);
    LPCWSTR t = L"Modifica le impostazioni del computer";
    TextOut(d, 24, 54, t, lstrlen(t));
    EndPaint(h, &ps);
    return 0;
  }
  case WM_DRAWITEM: {
    auto a = (DRAWITEMSTRUCT *)l;
    int j = a->CtlID - 100;
    if (j < 0 || j >= 8)
      break;
    auto &i = items[j];
    auto d = a->hDC;
    RECT r = a->rcItem;
    SetDCBrushColor(d, j == hot ? RGB(229, 243, 255) : RGB(255, 255, 255));
    FillRect(d, &r, (HBRUSH)GetStockObject(DC_BRUSH));
    if (j == hot) {
      SetDCBrushColor(d, RGB(172, 213, 246));
      FrameRect(d, &r, (HBRUSH)GetStockObject(DC_BRUSH));
    }
    DrawIconEx(d, 10, 18, i.icon, 32, 32, 0, NULL, DI_NORMAL);
    SetBkMode(d, TRANSPARENT);
    SetTextColor(d, RGB(30, 119, 33));
    SelectObject(d, title);
    TextOut(d, 54, 11, i.title, lstrlen(i.title));
    SetTextColor(d, RGB(0, 87, 176));
    SelectObject(d, normal);
    TextOut(d, 55, 38, i.sub, lstrlen(i.sub));
    if (a->itemState & ODS_FOCUS)
      DrawFocusRect(d, &r);
    return TRUE;
  }
  case WM_COMMAND: {
    int id = LOWORD(w);
    if (id == 10 && HIWORD(w) == EN_CHANGE)
      layout(h);
    if (id == 11)
      launch(h, NULL);
    if (id >= 100 && id < 108 && HIWORD(w) == BN_CLICKED) {
      auto &i = items[id - 100];
      if (!i.alt)
        launch(h, i.cmd);
      else {
        HMENU u = CreatePopupMenu();
        WCHAR text[150];
        lstrcpy(text, i.sub);
        WCHAR *sep = wcschr(text, L'·');
        *sep = 0;
        AppendMenu(u, 0, 1, text);
        AppendMenu(u, 0, 2, sep + 1);
        RECT r;
        GetWindowRect(i.button, &r);
        int k = TrackPopupMenu(u, TPM_RETURNCMD, r.left + 54, r.top + 52, 0, h,
                               NULL);
        DestroyMenu(u);
        if (k)
          launch(h, k == 1 ? i.cmd : i.alt);
      }
    }
    return 0;
  }
  case WM_DESTROY:
    PostQuitMessage(0);
    return 0;
  }
  return DefWindowProc(h, m, w, l);
}
int main() {
  HWND old = FindWindow(L"SevenLab.Panel", 0);
  if (old) {
    ShowWindow(old, SW_RESTORE);
    SetForegroundWindow(old);
    return 0;
  }
  WNDCLASS c = {};
  c.lpszClassName = L"SevenLab.Panel";
  c.lpfnWndProc = proc;
  c.hInstance = GetModuleHandle(0);
  c.hCursor = LoadCursor(NULL, IDC_ARROW);
  c.hbrBackground = (HBRUSH)GetStockObject(WHITE_BRUSH);
  ExtractIconEx(L"control.exe", 0, &c.hIcon, 0, 1);
  RegisterClass(&c);
  HWND h = CreateWindow(c.lpszClassName, L"Pannello di controllo",
                        WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN | WS_VISIBLE, 48,
                        89, 804, 488, NULL, NULL, c.hInstance, 0);
  if (!h)
    return 1;
  MSG msg;
  while (GetMessage(&msg, 0, 0, 0) > 0)
    if (!IsDialogMessage(h, &msg)) {
      TranslateMessage(&msg);
      DispatchMessage(&msg);
    }
  return 0;
}
