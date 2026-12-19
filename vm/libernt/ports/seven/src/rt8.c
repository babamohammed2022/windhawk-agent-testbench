#include <windows.h>
#define X __declspec(dllexport) HRESULT WINAPI
X RoGetActivationFactory(void*a,void*b,void**p){*p=0;return E_NOTIMPL;} X RoInitialize(int a){return E_NOTIMPL;} X RoUninitialize(){return 0;} X WindowsCreateString(void*a,int n,void**p){*p=0;return E_NOTIMPL;} X WindowsDeleteString(void*p){return 0;} __declspec(dllexport) WCHAR* WindowsGetStringRawBuffer(void*a,int*n){if(n)*n=0;return L"";}
X RoActivateInstance(void*a,void**p){*p=0;return E_NOTIMPL;}
