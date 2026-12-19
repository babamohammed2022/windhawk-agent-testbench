import struct,re

def paint(raw,k):
 off,w,h,_,depth=struct.unpack_from('<IiiHH',raw)
 if depth!=24 or not k.startswith('NORMAL_'):return raw
 name=k[7:-4];data=bytearray(raw);stride=(w*3+3)//4*4
 if not name.startswith(('FRAME','SMALLFRAME','TOOLBAR','EXPLORERBAR','STATUS','SCROLL','NORMALGROUP','SPECIALGROUP','PLACEBAR','GRIPPER','SEPARATOR','BUTTON','LISTVIEWHEADER')):return raw
 for y in range(h):
  for x in range(w):
   i=off+(h-1-y)*stride+x*3;b,g,r=raw[i:i+3]
   if r>230 and b>230 and g<40:continue
   if name.startswith(('FRAME','SMALLFRAME')):
    z=y%(h//2);f=z/max(1,h//2-1);t=1-f if 'CAPTION' in name else 0.25
    c=(int(110+t*104),int(165+t*74),int(214+t*40)) if y<h//2 else (179,201,222)
    if 'CAPTION' in name and z==0:c=(91,133,166)
    if 'CAPTION' in name and z==1:c=(236,251,255)
    if ('LEFT' in name and x==0) or ('RIGHT' in name and x==w-1) or ('BOTTOM' in name and z==h//2-1):c=(73,110,144)
   elif 'BACKGROUND' in name or 'STATUS' in name:
    f=y/max(1,h-1);c=(int(250-46*f),int(254-28*f),int(255-5*f)) if y<h-1 else (170,194,218)
   elif max(r,g,b)-min(r,g,b)<20:
    v=max(24,min(250,int(272-r*1.12)));c=(v,min(255,v+3),min(255,v+7))
   else:continue
   data[i:i+3]=bytes(c[::-1])
 return data

def lighten(s):
 if any(x in s.split(']')[0] for x in ('Dark','Liquid','StartPanel','TaskBar','Taskbar','TaskBand','SysMetrics')):return s
 def conv(m):
  key=m[1].lower();v=list(map(int,m[2].split()))
  if max(v)-min(v)>22:return m[0]
  if 'textcolor' in key and v[0]>150:return m[1]+' = 22 44 67'
  if v[0]<80 and 'text' not in key:return m[1]+' = '+('166 186 204' if 'border' in key or 'shadow' in key else '234 242 251')
  return m[0]
 return re.sub(r'(?im)^(\w*color(?:hint)?) = (\d+ \d+ \d+)',conv,s)
