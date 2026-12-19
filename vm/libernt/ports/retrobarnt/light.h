void light() {
  HKEY k;
  DWORD n = 1;
  if (!RegCreateKeyW(
          HKEY_CURRENT_USER,
          L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
          &k)) {
    RegSetValueExW(k, L"AppsUseLightTheme", 0, REG_DWORD, (BYTE *)&n, 4);
    RegSetValueExW(k, L"SystemUsesLightTheme", 0, REG_DWORD, (BYTE *)&n, 4);
    RegCloseKey(k);
  }
  SendNotifyMessageW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                     (LPARAM)L"ImmersiveColorSet");
}
