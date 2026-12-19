"""Aero 7 for the pinned LiberNT x64 LiveCD. All processing is offline."""
from pathlib import Path
import argparse,hashlib,tempfile,zipfile,sys,subprocess,os,shutil,json
import pycdlib
from PIL import Image, ImageOps
root=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('iso',type=Path);p.add_argument('pane',type=Path);p.add_argument('wallpaper',type=Path);p.add_argument('openshell',type=Path);p.add_argument('output',type=Path);p.add_argument('--art',type=Path);p.add_argument('--photo',type=Path)
a=p.parse_args()
def verify(f,expected):
 h=hashlib.sha256()
 with f.open('rb') as q:
  for v in iter(lambda:q.read(1<<20),b''):h.update(v)
 if h.hexdigest()!=expected:raise SystemExit('Wrong SHA-256: '+str(f))
if a.output.exists() or a.output.is_symlink():raise SystemExit('Select a new output file')
verify(a.iso,'16b4d9755b18ed864f1d95035de10919e7070fef477de5a2c0aa15399e891a33')
verify(a.pane,'d8888e3044c94a7ff1aa324758b6414f391044613bd611c972cb01f9a1ff85fe')
verify(a.openshell/'StartMenuDLL.dll','fb57ed36f3d2d89aab384c7ed5d48d445132c318a7bb0dc94f927bb9331e8d3d')
with tempfile.TemporaryDirectory(dir=a.output.resolve().parent) as td:
 w=Path(td)
 for ext in ('*.py','*.dll','*.exe','*.json'):
  for f in root.glob(ext):shutil.copyfile(f,w/f.name)
 for ext in ('*.exe','*.dll'):
  for f in (root/'bin').glob(ext):shutil.copyfile(f,w/f.name)
 shutil.copyfile(a.iso,w/'cd.iso');s=pycdlib.PyCdlib();s.open(str(w/'cd.iso'))
 for f in ('system32/shell32.dll','Resources/Themes/Aero/aero.msstyles','system32/control.exe','system32/taskmgr.exe','system32/cmd.exe','system32/wordpad.exe','regedit.exe','explorer.exe','system32/appwiz.cpl','system32/desk.cpl','system32/sysdm.cpl','system32/zipfldr.dll'):
  s.get_file_from_iso(str(w/('orig.dll' if f.endswith('shell32.dll') else Path(f).name)),iso_path='/Windows/'+f)
 s.close()
 with zipfile.ZipFile(a.pane) as z:
  for f in ['shell32.dll','imageres.dll']:z.extract('Pane7/SystemResources/'+f,w)
 shutil.copyfile(w/'Pane7/SystemResources/imageres.dll',w/'image.dll')
 osdir=w/'os/PFiles/Open-Shell';(osdir/'Skins').mkdir(parents=True)
 for f in ['StartMenuDLL.dll','StartMenu.exe','StartMenuL10N.ini','Skins/Windows Aero.skin7','Skins/Windows Aero.skin','Skins/Windows Basic.skin','Skins/Classic Skin.skin7']:shutil.copyfile(a.openshell/f,osdir/f)
 (w/'cache').mkdir()
 if a.art:
  for name,url,sha,size in json.loads((root/'art.json').read_text()):
   verify(a.art/name,sha);shutil.copyfile(a.art/name,w/'cache'/name)
 im=ImageOps.fit(Image.open(a.wallpaper).convert('RGB'),(1024,768),Image.Resampling.LANCZOS,centering=(0.74,0.5));im.save(w/'BlueHorizon.png');im.save(w/'bg.bmp')
 for script in ['style','moreicons','res2','atlas','more','shell','skin']:
  print('Building:',script,flush=True);subprocess.run([sys.executable,script+'.py'],cwd=w,check=True)
 verify(w/'enhanced.dll','e83435266a23cdaaa940dfb9e6fa32b1c6785c99d90569d7977b814efc75a15d')
 print('Theme SHA256:',hashlib.sha256((w/'glass.msstyles').read_bytes()).hexdigest())
 if a.photo: ImageOps.fit(Image.open(a.photo).convert('RGB'),(120,120)).save(w/'user.bmp')
 else:
  photo=Image.new('RGB',(120,120),'#238ad8');ico=Image.open(w/'image5317.png').convert('RGBA');ico.thumbnail((100,100));photo.paste(ico,((120-ico.width)//2,(120-ico.height)//2),ico);photo.save(w/'user.bmp')
 subprocess.run([sys.executable,'make.py'],cwd=w,check=True)
 os.link(w/'Aero7.iso',a.output)
 print('LiveCD:',a.output,' | Win+R: glass.exe')
