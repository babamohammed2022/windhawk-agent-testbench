// Optional, read-only preflight except for lab-status.json. No elevation or
// downloads.
#include <windows.h>
#include <stdio.h>
#include <shellapi.h>
static int file(const char *p) {
  DWORD v = GetFileAttributesA(p);
  return v != INVALID_FILE_ATTRIBUTES && !(v & FILE_ATTRIBUTE_DIRECTORY);
}
int WINAPI WinMain(HINSTANCE a, HINSTANCE b, LPSTR args, int n) {
  char root[MAX_PATH], text[1100], json[512];
  DWORD len = GetModuleFileNameA(NULL, root, sizeof(root));
  if (!len || len >= MAX_PATH || !strrchr(root, '\\'))
    return 10;
  *strrchr(root, '\\') = 0;
  if (!SetCurrentDirectoryA(root))
    return 11;
  int ui = file("BenchDesk.exe"), native = file("Native.exe"),
      catalog = file("windhawk.json"),
      sdk = file("w64devkit\\bin\\g++.exe") ||
            file("C:\\w64devkit\\bin\\g++.exe"),
      shim = file("runtime\\shim.o") && file("runtime\\hook.o") &&
             file("runtime\\trampoline.o") && file("runtime\\buffer.o") &&
             file("runtime\\hde64.o");
  snprintf(json, sizeof(json),
           "{\"schema\":1,\"scope\":\"file-presence-only\",\"benchdesk\":%d,"
           "\"native\":%d,\"catalog\":%d,\"gcc\":%d,\"shim_objects\":%d,\"mod_"
           "test\":\"not_run\"}\n",
           ui, native, catalog, sdk, shim);
  FILE *f = fopen("lab-status.json", "wb");
  int saved = 0;
  if (f) {
    int ok = fputs(json, f) >= 0;
    saved = fclose(f) == 0 && ok;
  }
  if (!lstrcmpiA(args, "--check"))
    return !saved ? 12 : !ui ? 13 : !(native && sdk && shim && catalog) ? 2 : 0;
  snprintf(
      text, sizeof(text),
      "BenchDesk   /   LiberNT     |     %s\n\nFile presenti (non e' un test "
      "della mod)\n\nInterfaccia Win32:   %s\nCatalogo locale:   %s\nWorker di "
      "build:   %s\nOggetti shim:   %s\nCompilatore GCC:   %s\n\n%s\n\nF8  "
      "Catalogo      F9  Prepara      F10  Prova\nLa LiveCD puo' operare come "
      "SYSTEM. Usa solo mod fidate.\n\nAprire BenchDesk?",
      root, ui ? "OK" : "assente", catalog ? "OK" : "assente",
      native ? "OK" : "assente", shim ? "OK" : "incompleti",
      sdk ? "presente" : "non installato (profilo Lite)",
      saved ? "Rapporto salvato: lab-status.json" : "Rapporto non scrivibile");
  if (MessageBoxA(NULL, text, "Windhawk Mod Lab  |  Preflight",
                  MB_YESNO | MB_ICONINFORMATION) != IDYES)
    return 0;
  if (!ui || (INT_PTR)ShellExecuteA(NULL, "open", ".\\BenchDesk.exe", NULL,
                                    root, SW_SHOW) <= 32) {
    MessageBoxA(NULL, "Avvio non riuscito", "Lab", MB_ICONERROR);
    return 13;
  }
  return 0;
}
