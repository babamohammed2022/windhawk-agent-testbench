#include <windows.h>
#include <commctrl.h>
#include <math.h>
static HFONT font;
void hand(HDC dc, double v, int r, int pen, COLORREF color) {
  HPEN s = CreatePen(PS_SOLID, pen, color), old = SelectObject(dc, s);
  MoveToEx(dc, 300, 116, NULL);
  LineTo(dc, 300 + sin(v * 6.283185) * r, 116 - cos(v * 6.283185) * r);
  SelectObject(dc, old);
  DeleteObject(s);
}
LRESULT CALLBACK proc(HWND h, UINT m, WPARAM a, LPARAM b) {
  switch (m) {
  case WM_CREATE: {
    font = CreateFontW(-15, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, L"Segoe UI");
    HWND link = CreateWindowW(L"BUTTON", L"Modifica impostazioni data e ora...",
                              WS_CHILD | WS_VISIBLE | BS_FLAT, 0, 234, 380, 35,
                              h, (HMENU)101, NULL, 0);
    SendMessage(link, WM_SETFONT, (WPARAM)font, TRUE);
    SetTimer(h, 1, 1000, NULL);
    return 0;
  }
  case WM_TIMER: {
    RECT r = {236, 42, 375, 217};
    InvalidateRect(h, &r, FALSE);
    return 0;
  }
  case WM_PAINT: {
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(h, &ps);
    RECT r = {0, 0, 380, 234};
    FillRect(dc, &r, GetStockObject(WHITE_BRUSH));
    SelectObject(dc, font);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(0, 82, 162));
    SYSTEMTIME st;
    GetLocalTime(&st);
    WCHAR label[140];
    GetDateFormatW(0x410, 0, &st, L"dddd d MMMM yyyy", label, 140);
    r.top = 11;
    DrawTextW(dc, label, -1, &r, DT_CENTER | DT_SINGLELINE);
    SYSTEMTIME day = st;
    day.wDay = 1;
    day.wHour = 0;
    day.wMinute = 0;
    day.wSecond = 0;
    FILETIME ft;
    SystemTimeToFileTime(&day, &ft);
    FileTimeToSystemTime(&ft, &day);
    int start = (day.wDayOfWeek + 6) % 7;
    int days[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (st.wYear % 4 == 0 && (st.wYear % 100 != 0 || st.wYear % 400 == 0))
      days[1]++;
    RECT head = {12, 40, 226, 64};
    GetDateFormatW(0x410, 0, &st, L"MMMM yyyy", label, 140);
    DrawTextW(dc, label, -1, &head, DT_CENTER | DT_SINGLELINE);
    SetTextColor(dc, RGB(40, 48, 63));
    for (int j = -7; j < 42; j++) {
      int x = 12 + ((j + 7) % 7) * 30, y = 66 + ((j + 7) / 7) * 22;
      RECT q = {x, y, x + 29, y + 21};
      int d = j - start + 1;
      if (j < 0)
        lstrcpyW(label, (WCHAR *[]){L"Lu", L"Ma", L"Me", L"Gi", L"Ve", L"Sa",
                                    L"Do"}[j + 7]);
      else {
        if (d < 1 || d > days[st.wMonth - 1])
          continue;
        if (d == st.wDay) {
          SetDCBrushColor(dc, RGB(204, 234, 255));
          FillRect(dc, &q, GetStockObject(DC_BRUSH));
          SetDCBrushColor(dc, RGB(27, 136, 204));
          FrameRect(dc, &q, GetStockObject(DC_BRUSH));
        }
        wsprintfW(label, L"%d", d);
      }
      DrawTextW(dc, label, -1, &q, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    }
    SelectObject(dc, GetStockObject(DC_PEN));
    SelectObject(dc, GetStockObject(DC_BRUSH));
    for (int i = 60; i >= 52; i--) {
      COLORREF c = i == 60   ? RGB(100, 112, 124)
                   : i == 53 ? RGB(126, 140, 154)
                   : i == 52 ? RGB(255, 255, 255)
                             : RGB(200 + (i % 4) * 12, 209 + (i % 4) * 11,
                                   217 + (i % 4) * 10);
      SetDCPenColor(dc, c);
      SetDCBrushColor(dc, c);
      Ellipse(dc, 300 - i, 116 - i, 301 + i, 117 + i);
    }
    SetTextColor(dc, RGB(32, 46, 59));
    for (int j = 1; j <= 12; j++) {
      int x = 300 + sin(j * 6.283185 / 12) * 42,
          y = 116 - cos(j * 6.283185 / 12) * 42;
      RECT z = {x - 11, y - 10, x + 11, y + 10};
      wsprintfW(label, L"%d", j);
      DrawTextW(dc, label, -1, &z, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    }
    hand(dc, (st.wHour + st.wMinute / 60.) / 12, 26, 4, RGB(30, 37, 48));
    hand(dc, st.wMinute / 60., 37, 3, RGB(28, 38, 43));
    hand(dc, st.wSecond / 60., 47, 1, RGB(202, 30, 25));
    GetTimeFormatW(0x410, 0, &st, L"HH:mm:ss", label, 140);
    RECT t = {230, 186, 370, 214};
    DrawTextW(dc, label, -1, &t, DT_CENTER | DT_SINGLELINE);
    EndPaint(h, &ps);
    return 0;
  }
  case WM_COMMAND:
    if (LOWORD(a) == 101) {
      WinExec("control.exe timedate.cpl", SW_SHOW);
      DestroyWindow(h);
    }
    return 0;
  case WM_ACTIVATE:
    if (LOWORD(a) == WA_INACTIVE)
      PostMessage(h, WM_CLOSE, 0, 0);
    break;
  case WM_DESTROY:
    DeleteObject(font);
    PostQuitMessage(0);
    return 0;
  }
  return DefWindowProcW(h, m, a, b);
}
int main() {
  HWND prior = FindWindowW(L"Aero7Clock", 0);
  if (prior) {
    PostMessageW(prior, WM_CLOSE, 0, 0);
    return 0;
  }
  INITCOMMONCONTROLSEX cc = {sizeof(cc), ICC_DATE_CLASSES};
  InitCommonControlsEx(&cc);
  WNDCLASSW c = {0};
  c.hInstance = GetModuleHandleW(0);
  c.lpfnWndProc = proc;
  c.lpszClassName = L"Aero7Clock";
  c.hbrBackground = GetStockObject(WHITE_BRUSH);
  c.hCursor = LoadCursor(NULL, IDC_ARROW);
  RegisterClassW(&c);
  HWND h =
      CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST, c.lpszClassName, L"",
                      WS_POPUP | WS_BORDER | WS_CLIPCHILDREN | WS_VISIBLE,
                      GetSystemMetrics(0) - 395, GetSystemMetrics(1) - 307, 382,
                      271, 0, 0, c.hInstance, 0);
  SetForegroundWindow(h);
  MSG msg;
  while (GetMessage(&msg, 0, 0, 0) > 0) {
    if (msg.message == WM_KEYDOWN && msg.wParam == VK_ESCAPE)
      break;
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
  }
  return 0;
}
