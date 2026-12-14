"""Loader diagnostics for the unchanged Action Center source on native Server."""
import ctypes,json,pathlib,re,subprocess,shutil
out=pathlib.Path('.sandbox/logs');out.mkdir(parents=True,exist_ok=True)
result={'scope':'Dependency inventory only, not Explorer/flyout verification','dependencies':[]}
dll=pathlib.Path('.sandbox/build/win7-action-center-recreation/win7-action-center-recreation.dll').resolve()
names=['wscapi.dll','winhttp.dll','bcrypt.dll','dwmapi.dll','propsys.dll']
if dll.exists():
 objdump=shutil.which('objdump')
 if objdump:
  p=subprocess.run([objdump,'-p',str(dll)],capture_output=True,text=True)
  (out/'mod-imports.log').write_text(p.stdout+p.stderr,encoding='utf-8')
  names=sorted(set(names+re.findall(r'DLL Name:\s*(\S+)',p.stdout)))
for name in names:
 item={'name':name}
 try:
  handle=ctypes.WinDLL(name);item.update(loadable=True);del handle
 except OSError as e:item.update(loadable=False,error=str(e),winerror=e.winerror)
 result['dependencies'].append(item)
 print('::notice::dependency '+json.dumps(item))
hostlog=out/'native-run.log'
if hostlog.exists():
 result['host_log']=hostlog.read_text(encoding='utf-8',errors='replace')
 for line in result['host_log'].splitlines()[:25]:print('::notice::host '+line.replace('%','%25'))
(out/'loader-diagnostics.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
