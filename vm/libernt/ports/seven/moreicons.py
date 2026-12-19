import pefile,io
from PIL import Image,ImageDraw
from icons import *;p=pefile.PE('orig.dll');src={x.id for r in p.DIRECTORY_ENTRY_RESOURCE.entries if r.id==14 for x in r.directory.entries};ids=sorted(set(entries(entries(0)[14]))&src);print(len(ids));im=Image.new('RGB',(700,52*((len(ids)+13)//14)),'#cedbea');d=ImageDraw.Draw(im)
for j,k in enumerate(ids):
 try:
  g=get(14,k);n=s.unpack_from('<H',g,4)[0];h=g[:6];r=b''
  for i in range(n):
   o=6+i*14;v=get(3,s.unpack_from('<H',g,o+12)[0]);h+=g[o:o+8]+s.pack('<II',len(v),6+16*n+len(r));r+=v
  ico=Image.open(io.BytesIO(h+r)).convert('RGBA');ico.thumbnail((64,64));ico.save(f'k{k}.png');ico.thumbnail((30,30));x=j%14*50;y=j//14*52;im.paste(ico,(x,y),ico);d.text((x,y+30),str(k),fill='black')
 except:pass
im.save('anteprima.png')
