#include <windows.h>
#include "links.h"
#include <windows.h>
#include <stdio.h>
#include "light.h"
void reg(int style) {
  HKEY k;
  DWORD one = 1, zero = 0;
  RegCreateKeyA(HKEY_CURRENT_USER, "Software\\OpenShell\\StartMenu", &k);
  RegSetValueExA(k, "ShowedStyle2", 0, REG_DWORD, (BYTE *)&one, 4);
  RegCloseKey(k);
  RegCreateKeyA(HKEY_CURRENT_USER, "Software\\OpenShell\\StartMenu\\Settings",
                &k);
  RegSetValueExA(k, "ShowedStyle2", 0, REG_DWORD, (BYTE *)&one, 4);
  RegSetValueExA(k, "MenuStyle", 0, REG_DWORD, (BYTE *)&style, 4);
  char photo[] = "X:\\Windows\\user.bmp";
  RegSetValueExA(k, "UserPicturePath", 0, REG_SZ, (BYTE *)photo, sizeof(photo));
  char *keys[] = {"EnableTouch",         "CheckWinUpdates",
                  "RecentPrograms",      "MainMenuAnimate",
                  "MainMenuAnimation",   "PreCacheIcons",
                  "RecentMetroApps",     "ShowFrequent",
                  "EnableJumplists",     "ShowStartScreenShortcut",
                  "StartScreenShortcut", "EnableDragDrop"};
  for (int i = 0; i < 12; i++)
    RegSetValueExA(k, keys[i], 0, REG_DWORD, (BYTE *)&zero, 4);
  for (int i = 0; i < 3; i++)
    RegSetValueExA(k, (char *[]){"SkinW7", "SkinC1", "SkinC2"}[i], 0, REG_SZ,
                   (BYTE *)"Windows Aero", 13);
  links(k);
  RegCloseKey(k);
}
void scheme(DWORD light) {
  HKEY k;
  DWORD yes = 1, no = 0, dark = !light;
  if (!RegCreateKeyA(HKEY_CURRENT_USER, "Software\\ReactOS\\DWM", &k)) {
    RegSetValueExA(k, "ColorScheme", 0, REG_DWORD, (BYTE *)&dark, 4);
    RegSetValueExA(k, "EnableContentBlur", 0, REG_DWORD, (BYTE *)&yes, 4);
    for (int i = 0; i < 3; i++)
      RegSetValueExA(
          k, (char *[]){"EnableBlur", "EnableAcrylic", "EnableShadows"}[i], 0,
          REG_DWORD, (BYTE *)&yes, 4);
    RegCloseKey(k);
  }
  HWND h = FindWindowExA(HWND_MESSAGE, NULL, "ReactOS.Dwm.Settings", NULL);
  if (h)
    SendNotifyMessageA(h, WM_SETTINGCHANGE, 0, 0);
  SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                      (LPARAM)L"Software\\ReactOS\\DWM", SMTO_ABORTIFHUNG, 800,
                      NULL);
}
void pins() {
  char a[MAX_PATH];
  CreateDirectoryA("X:\\Art\\pins", NULL);
  if (FAILED(SHGetFolderPathA(0, CSIDL_APPDATA | CSIDL_FLAG_CREATE, 0, 0, a)))
    return;
  strcat(a,
         "\\Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar");
  SHCreateDirectoryExA(0, a, NULL);
  char p[MAX_PATH], q[MAX_PATH];
  for (int i = 0; i < 4; i++) {
    char *title = (char *[]){"Esplora risorse", "Paint", "Calcolatrice",
                             "Blocco note"}[i];
    sprintf(p, "X:\\Pinned\\%s.lnk", title);
    sprintf(q, "%s\\%02d %s.lnk", a, i, title);
    CopyFileA(p, q, TRUE);
    sprintf(q, "X:\\Art\\pins\\%02d %s.lnk", i, title);
    CopyFileA(p, q, TRUE);
  }
}
void clean(int restore) {
  char path[MAX_PATH], f[MAX_PATH], t[MAX_PATH], dest[MAX_PATH];
  for (int i = 0; i < 2; i++) {
    if (FAILED(SHGetFolderPathA(
            0, i ? CSIDL_COMMON_DESKTOPDIRECTORY : CSIDL_DESKTOPDIRECTORY, 0, 0,
            path)) ||
        _strnicmp(path, "X:\\", 3))
      continue;
    sprintf(dest, "X:\\DesktopLinks%d", i);
    CreateDirectoryA(dest, NULL);
    sprintf(f, "%s\\*.lnk", restore ? dest : path);
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA(f, &fd);
    if (h == INVALID_HANDLE_VALUE)
      continue;
    do {
      if (strlen(fd.cFileName) + strlen(path) > 245)
        continue;
      sprintf(f, "%s\\%s", path, fd.cFileName);
      sprintf(t, "%s\\%s", dest, fd.cFileName);
      MoveFileA(restore ? t : f, restore ? f : t);
    } while (FindNextFileA(h, &fd));
    FindClose(h);
    SHChangeNotify(SHCNE_UPDATEDIR, SHCNF_PATHA, path, NULL);
  }
}
