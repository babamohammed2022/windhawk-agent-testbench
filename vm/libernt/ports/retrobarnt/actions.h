static BOOL bench, wasVisible;
static HWND hidden[64];
static int nh;
static HWND taskAt(int x) {
  return x >= 151 && bw > 0 && x < 151 + n * bw ? apps[(x - 151) / bw] : NULL;
}
static void desktop(void) {
  if (nh) {
    while (nh) {
      HWND w = hidden[--nh];
      if (IsWindow(w) && IsIconic(w))
        PostMessageW(w, WM_SYSCOMMAND, SC_RESTORE, 0);
    }
    return;
  }
  for (int i = 0; i < n; i++) {
    HWND w = apps[i];
    if (!IsIconic(w) && GetWindowLongPtrW(w, GWL_STYLE) & WS_MINIMIZEBOX) {
      hidden[nh++] = w;
      PostMessageW(w, WM_SYSCOMMAND, SC_MINIMIZE, 0);
    }
  }
}
static void context(HWND h, int x) {
  HWND w = taskAt(x);
  HMENU u = CreatePopupMenu();
  if (w) {
    AppendMenuW(u, 0, 10, L"Ripristina");
    AppendMenuW(u, 0, 11, L"Riduci a icona");
    AppendMenuW(u, 0, 12, L"Ingrandisci");
    AppendMenuW(u, MF_SEPARATOR, 0, NULL);
    AppendMenuW(u, 0, 13, L"Chiudi");
  } else {
    AppendMenuW(u, 0, 4, nh ? L"Ripristina finestre" : L"Mostra desktop");
    AppendMenuW(u, 0, 5, L"Data e ora");
    AppendMenuW(u, MF_SEPARATOR, 0, NULL);
    AppendMenuW(u, 0, 1, L"Gestione attivit\x00e0");
    AppendMenuW(u, 0, 2, L"Pannello di controllo");
    AppendMenuW(u, MF_SEPARATOR, 0, NULL);
    AppendMenuW(u, 0, 3, L"Ripristina barra LiberNT\tCtrl+F9");
  }
  SetForegroundWindow(h);
  int k = TrackPopupMenu(u, TPM_RETURNCMD | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON,
                         x, H - BH, 0, h, 0);
  DestroyMenu(u);
  if (k >= 10 && k <= 13 && IsWindow(w)) {
    UINT cmds[] = {SC_RESTORE, SC_MINIMIZE, SC_MAXIMIZE, SC_CLOSE};
    PostMessageW(w, WM_SYSCOMMAND, cmds[k - 10], 0);
  } else if (k == 3)
    DestroyWindow(h);
  else if (k == 4)
    desktop();
  else if (k == 5)
    WinExec("time7.exe", SW_SHOW);
  else if (k == 1 || k == 2)
    WinExec(k == 1 ? "taskmgr.exe" : "control.exe", SW_SHOW);
}
