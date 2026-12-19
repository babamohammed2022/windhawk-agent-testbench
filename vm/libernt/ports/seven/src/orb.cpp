#include <windows.h>
#include <stdio.h>
static HWND WINAPI tray(LPCWSTR c,LPCWSTR t){if(t && (ULONG_PTR)t>65535 && !wcscmp(t,L"AwtBenchTray")) {static HWND orig=NULL;if(!IsWindow(orig)){HWND k=NULL;while((k=FindWindowExW(NULL,k,c,NULL))){DWORD pid=0;GetWindowThreadProcessId(k,&pid);if(pid && pid!=GetCurrentProcessId()){orig=k;printf("LiberNT original tray pid=%lu\n",pid);break;}}}return orig;}return ((decltype(&FindWindowW))GetProcAddress(GetModuleHandleA("user32.dll"),"FindWindowW"))(c,t);}
extern "C" {decltype(&FindWindowW) __imp_FindWindowW=tray;}
static BOOL WINAPI relay(HWND h,UINT m,WPARAM a,LPARAM b){if(m==WM_SYSCOMMAND&&a==SC_TASKLIST){WinExec("X:\\Windows\\osprobe.exe",SW_SHOW);return 1;}return ((decltype(&PostMessageW))GetProcAddress(GetModuleHandleA("user32.dll"),"PostMessageW"))(h,m,a,b);}
extern "C" {decltype(&PostMessageW) __imp_PostMessageW=relay;}
#include <shellapi.h>
static HINSTANCE WINAPI launch(HWND w,LPCWSTR op,LPCWSTR path,LPCWSTR params,LPCWSTR dir,int display){
 auto run=(decltype(&ShellExecuteW))GetProcAddress(GetModuleHandleW(L"shell32.dll"),"ShellExecuteW");
 if(path&&(!op||!lstrcmpiW(op,L"open"))){const wchar_t* leaf=wcsrchr(path,L'\\');if(leaf){const wchar_t* files[][2]={{L"00 Esplora risorse.lnk",L"X:\\Windows\\explorer.exe"},{L"01 Paint.lnk",L"X:\\Windows\\system32\\mspaint.exe"},{L"02 Calcolatrice.lnk",L"X:\\Windows\\system32\\calc.exe"},{L"03 Blocco note.lnk",L"X:\\Windows\\system32\\notepad.exe"}};for(auto &p:files)if(!lstrcmpiW(leaf+1,p[0]))return run(NULL,NULL,p[1],NULL,NULL,SW_SHOWNORMAL);}}
 return run(w,op,path,params,dir,display);
}
extern "C" {decltype(&ShellExecuteW) __imp_ShellExecuteW=launch;}
