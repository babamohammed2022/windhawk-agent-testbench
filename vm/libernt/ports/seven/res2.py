import struct,pefile,glob
from PIL import Image
p=pefile.PE('orig.dll');d={r.id:{k.id:k.directory.entries[0].data.struct for k in r.directory.entries} for r in p.DIRECTORY_ENTRY_RESOURCE.entries if r.id in (3,14)};b=bytearray(open('orig.dll','rb').read());count=0;groups=set()
for f in glob.glob('k*.png'):
 k=int(f[1:-4]);
 if k>512 or k in [50,51,52,53]:continue
 src=Image.open(f).convert('RGBA');r=d[14][k];g=p.get_data(r.OffsetToData,r.Size)
 for pos in range(6,len(g)-1,14):
  w,h,_,_,_,bits,n,idx=struct.unpack_from('<BBBBHHIH',g,pos);r=d[3][idx];a=p.get_offset_from_rva(r.OffsetToData);stride=(w+31)//32*4
  if not w or w!=h or bits!=32 or r.Size!=40+w*w*4+stride*w or b[a]!=40:continue
  im=src.resize((w,w),Image.Resampling.LANCZOS).transpose(Image.Transpose.FLIP_TOP_BOTTOM);mask=bytearray(w*stride)
  for y in range(w):
   for x in range(w):
    if im.getpixel((x,y))[3]<8:mask[y*stride+x//8]|=128>>(x%8)
  b[a+40:a+r.Size]=im.tobytes('raw','BGRA')+mask;count+=1;groups.add(k)
assert len(b)==len(p.__data__);open('enhanced.dll','wb').write(b);print(count,len(groups))
