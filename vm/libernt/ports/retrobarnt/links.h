#include <shlobj.h>
void linkapp(const WCHAR *title, const WCHAR *target) {
  IShellLinkW *lnk = NULL;
  IPersistFile *p = NULL;
  WCHAR path[MAX_PATH];
  if (GetFileAttributesW(target) == INVALID_FILE_ATTRIBUTES)
    return;
  if (SUCCEEDED(CoCreateInstance(&CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER,
                                 &IID_IShellLinkW, (void **)&lnk))) {
    lnk->lpVtbl->SetPath(lnk, target);
    lnk->lpVtbl->SetDescription(lnk, title);
    lnk->lpVtbl->SetIconLocation(lnk, target, 0);
    if (SUCCEEDED(
            lnk->lpVtbl->QueryInterface(lnk, &IID_IPersistFile, (void **)&p))) {
      wsprintfW(path, L"X:\\Pinned\\%s.lnk", title);
      p->lpVtbl->Save(p, path, TRUE);
      p->lpVtbl->Release(p);
    }
    lnk->lpVtbl->Release(lnk);
  }
}
void links(HKEY k) {
  CreateDirectoryW(L"X:\\Pinned", 0);
  OleInitialize(0);
  linkapp(L"Blocco note", L"X:\\Windows\\system32\\notepad.exe");
  linkapp(L"Esplora risorse", L"X:\\Windows\\explorer.exe");
  linkapp(L"Calcolatrice", L"X:\\Windows\\system32\\calc.exe");
  linkapp(L"Gestione attivita", L"X:\\Windows\\system32\\taskmgr.exe");
  linkapp(L"Paint", L"X:\\Windows\\system32\\mspaint.exe");
  linkapp(L"Prompt dei comandi", L"X:\\Windows\\system32\\cmd.exe");
  linkapp(L"Pannello di controllo", L"X:\\Windows\\system32\\control.exe");
  linkapp(L"Registro di sistema", L"X:\\Windows\\regedit.exe");
  linkapp(L"WordPad", L"X:\\Windows\\system32\\wordpad.exe");
  OleUninitialize();
  DWORD one = 1;
  RegSetValueExA(k, "PinnedPrograms", 0, REG_DWORD, (BYTE *)&one, 4);
  char path[] = "X:\\Pinned";
  RegSetValueExA(k, "PinnedItemsPath", 0, REG_SZ, (BYTE *)path, sizeof(path));
  char items[] =
      "Item1.Command=user_files\0Item1.Label=Utente\0Item1.Settings="
      "NOEXPAND\0Item2.Command=user_documents\0Item2.Label=Documenti\0Item2."
      "Settings=NOEXPAND\0Item3.Command=user_pictures\0Item3.Label="
      "Immagini\0Item3.Settings=NOEXPAND\0Item4.Command=user_music\0Item4."
      "Label=Musica\0Item4.Settings=NOEXPAND\0Item5.Command=separator\0Item6."
      "Command=computer\0Item6.Label=Computer\0Item6.Settings=NOEXPAND\0Item7."
      "Command=network\0Item7.Label=Rete\0Item7.Settings=NOEXPAND\0Item8."
      "Command=separator\0Item9.Command=control_panel\0Item9.Label=Pannello di "
      "controllo\0Item9.Settings=NOEXPAND\0Item10.Command=devices\0Item10."
      "Label=Dispositivi e stampanti\0Item11.Command=help\0Item11.Label=Guida "
      "e supporto\0Item12.Command=run\0Item12.Label=Esegui...\0";
  RegSetValueExA(k, "MenuItems7", 0, REG_MULTI_SZ, (BYTE *)items,
                 sizeof(items));
}
