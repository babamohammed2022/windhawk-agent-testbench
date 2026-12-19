from PIL import Image,ImageDraw
import pefile,io,struct as s
import struct as s
b=open('image.dll','rb').read()[352:]
def entries(i):
 i&=0x7fffffff;return dict(s.unpack_from('<II',b,i+16+j*8) for j in range(sum(s.unpack_from('<HH',b,i+12))))
def get(t,k):
 off=next(iter(entries(entries(entries(0)[t])[k]).values()));a,n=s.unpack_from('<II',b,off);return b[a-416:a-416+n]
for file in ["image"]:
 d={14:entries(entries(0)[14])};im=Image.new('RGB',(800,50*18),'#d0dfed');draw=ImageDraw.Draw(im)
 for j,k in enumerate(d[14]):
  try:
   g=get(14,k);n=s.unpack_from('<H',g,4)[0];h=g[:6];r=b''
   for i in range(n):
    o=6+i*14;v=get(3,s.unpack_from('<H',g,o+12)[0]);h+=g[o:o+8]+s.pack('<II',len(v),6+16*n+len(r));r+=v
   ico=Image.open(io.BytesIO(h+r)).convert('RGBA');ico.thumbnail((128,128));ico.save(f'{file}{k}.png');ico.thumbnail((31,31));x=j%16*50;y=j//16*50;im.paste(ico,(x,y),ico);draw.text((x,y+31),str(k),fill='black')
  except Exception:pass
 im.save(''+file+'.png')
