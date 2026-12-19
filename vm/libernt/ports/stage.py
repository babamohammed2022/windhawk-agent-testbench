"""Update an existing RetroBarNT Vista LiveCD, offline, never in-place."""
import sys,pycdlib,hashlib
from pathlib import Path
src,dst=map(Path,sys.argv[1:]);root=Path(__file__).resolve().parent/'bin'
if dst.exists():sys.exit('Choose a new output file')
s=pycdlib.PyCdlib();s.open(str(src))
for line in (root/'SHA256SUMS').read_text().splitlines():
 digest,name=line.split(); assert name in ('RetroBarNT.exe','osprobe.exe','time7.exe')
 f=root/name
 if hashlib.sha256(f.read_bytes()).hexdigest()!=digest:sys.exit('Digest mismatch '+name)
 p='/Windows/'+name;s.rm_file(iso_path=p);s.add_file(str(f),iso_path=p)
s.write(str(dst));s.close()
