import pefile,struct,re
from pathlib import Path
f=Path('os/PFiles/Open-Shell/Skins/Windows Aero.skin7');data=bytearray(f.read_bytes());p=pefile.PE(data=data)
for a in p.DIRECTORY_ENTRY_RESOURCE.entries:
 for x in a.directory.entries:
  r=x.directory.entries[0].data.struct;o=p.get_offset_from_rva(r.OffsetToData);raw=bytes(data[o:o+r.Size])
  if str(a.name)=='SKIN' and x.id==1:
   text=raw.decode('utf8');text=re.sub(r'(?m)^;[^\n]*\n','',text);text=re.sub(r'(?m)^Main2?_opacity=.*$',lambda m:m[0].split('=')[0]+'=solid',text);text=re.sub(r'(?m)^(Main_bitmap(?:_search|_jump)?_mask)=.*$',r'\1=0',text);text=text.replace('Main_bitmap=1\n','Main_bitmap=1\nMain_background=#213F60\n');text=text.replace('Main2_text_color=#FFFFFF,#FFFFFF,#7F7F7F,#7F7F7F','Main2_text_color=#FFFFFF,#FFFFFF,#DDEEFF,#DDEEFF');b=text.encode();assert len(b)<len(raw);data[o:o+r.Size]=b.ljust(r.Size,b' ')
  if a.id==2 and x.id in (1,8,13):
   off,w,h,_,d=struct.unpack_from('<IiiHH',raw);assert d==32 and h==385
   for y in range(h):
    t=y/h;glow=round(28*t+16*max(0,(t-.76)/.24))
    for i in range(w):
     j=o+off+4*(w*y+i);v=data[j:j+4];
     if v[3]<255 or (x.id==1 and 20<=i<=25):
      k=36 if i in (1,w-2) else 0;data[j:j+4]=bytes([78+glow+k,46+glow+k,22+glow+k,255])
assert len(data)==f.stat().st_size;f.write_bytes(data)
