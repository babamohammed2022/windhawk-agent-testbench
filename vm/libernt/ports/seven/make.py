import pycdlib,re
b=open('test.dll','rb').read();open('patched.dll','wb').write(re.sub(b'api-ms-win-core-winrt[^\\0]+dll',lambda m:b'rt.dll'.ljust(len(m[0]),b'\0'),b,flags=re.I));s=pycdlib.PyCdlib();s.open('cd.iso');
from pathlib import Path
for f in ['bg.bmp','Panel7.exe','SevenFrame.exe','glass.exe','time7.exe','mod.exe','bar.exe','seven.json','rt.dll','libwinpthread-1.dll','patched.dll','widget.json','widget.dll','osprobe.exe','user.bmp']:s.add_file(f,iso_path='/Windows/'+('test.dll' if f=='patched.dll' else f))
def sub(f,p):s.rm_file(iso_path=p);s.add_file(f,iso_path=p)
sub('BlueHorizon.png','/Windows/Web/Wallpaper/BlueHorizon.png');sub('enhanced.dll','/Windows/system32/shell32.dll');sub('glass.msstyles','/Windows/Resources/Themes/Aero/aero.msstyles')
for n in Path('.').glob('new-*'):
 f=n.name[4:];sub(str(n),('/Windows/' if f in ['regedit.exe','explorer.exe'] else '/Windows/system32/')+f)
for name in ['OS','OS/Skins','Art']:s.add_directory(iso_path='/'+name)
for f in Path('cache').glob('*.dll'):s.add_file(str(f),iso_path='/Art/'+f.name)
for f in ['StartMenu.exe','StartMenuL10N.ini','Skins/Windows Aero.skin7','Skins/Windows Aero.skin','Skins/Windows Basic.skin','Skins/Classic Skin.skin7']:s.add_file('os/PFiles/Open-Shell/'+f,iso_path='/OS/'+f)
for f in ['StartMenuDLL.dll','oscompat.dll']:s.add_file(f,iso_path='/OS/'+f)
s.write('Aero7.iso')
