import pefile,struct,sys,hashlib
from PIL import Image
raw=open(sys.argv[1],'rb').read()
if hashlib.sha256(raw).hexdigest()!='a6cc55ca703ebcf688e0581c1606c9a183032f744c4c2c6ecabe7e7c782df172': raise SystemExit('Unsupported ExplorerFrame.dll digest')
p=pefile.PE(data=raw,fast_load=True);p.parse_data_directories([2]);
with open('bin/arrows.h','w') as f:
 for a in p.DIRECTORY_ENTRY_RESOURCE.entries:
  if a.id==2:
   for x in a.directory.entries:
    if x.id not in (281,582,583,584,34562):continue
    r=x.directory.entries[0].data.struct;b=p.get_data(r.OffsetToData,r.Size);o,w,h,_,d=struct.unpack_from('<IiiHH',b);assert d==32
    im=Image.frombytes('RGBA',(w,h),b[o:],'raw','BGRA',0,-1);print('static const unsigned res%d[]={'%x.id,file=f)
    for red,g,blue,alpha in im.getdata():print('0x%02x%02x%02x%02x,'%(alpha,red,g,blue),file=f)
    print('};',file=f)
