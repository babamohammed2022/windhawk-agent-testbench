#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef BOOL (*Init)(void);
typedef void (*Stage)(void);
static int record(const char *stage, DWORD code) {
  FILE *f = fopen("result.json", "wb");
  if (!f)
    return 90;
  fprintf(f, "{\"stage\":\"%s\",\"code\":%lu}\n", stage, (unsigned long)code);
  fflush(f);
  fclose(f);
  return (int)code;
}
int WINAPI WinMain(HINSTANCE inst, HINSTANCE prev, LPSTR args, int show) {
  char dir[MAX_PATH];
  DWORD n = GetModuleFileNameA(NULL, dir, sizeof(dir));
  if (!n || n >= MAX_PATH || !strrchr(dir, '\\'))
    return 91;
  *strrchr(dir, '\\') = 0;
  if (!SetCurrentDirectoryA(dir))
    return 92;
  SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
  CreateDirectoryA("storage", NULL);
  _putenv("AWT_SETTINGS_JSON=D:\\BD\\settings.json");
  _putenv("AWT_MOD_LOG=D:\\BD\\mod.log");
  _putenv("AWT_STORAGE_DIR=D:\\BD\\storage");
  record("loading", 1);
  HMODULE m = LoadLibraryA(".\\mod.dll");
  if (!m)
    return record("load_failed", GetLastError());
  Init init = (Init)GetProcAddress(m, "Wh_ModInit");
  Init apply = (Init)GetProcAddress(m, "AwtModInitReturned");
  Stage after = (Stage)GetProcAddress(m, "Wh_ModAfterInit");
  if (!init || !apply)
    return record("missing_export", 2);
  record("initializing", 3);
  if (!init())
    return record("init_refused", 4);
  record("applying", 5);
  if (!apply())
    return record("apply_failed", 6);
  record("after_init", 7);
  if (after)
    after();
  record("initialized", 0);
  MSG msg;
  while (GetMessageW(&msg, NULL, 0, 0) > 0) {
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
  }
  return 0;
}
