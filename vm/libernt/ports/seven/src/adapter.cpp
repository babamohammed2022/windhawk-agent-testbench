#include <windows.h>
BOOL WhTool_ModInit();void WINAPI EntryPoint_Hook();
extern "C" BOOL Begin(){return WhTool_ModInit();}
extern "C" void Launch(){CreateThread(0,0,[](void*)->DWORD{EntryPoint_Hook();return 0;},0,0,0);}
