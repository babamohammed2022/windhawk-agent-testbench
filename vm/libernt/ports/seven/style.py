from surfaces import *
import re,struct,pefile
from PIL import Image,ImageDraw
p=pefile.PE('aero.msstyles');b=bytearray(p.__data__)
colors={'ActiveCaption':'140 184 225','Background':'58 110 165','Btnface':'240 240 240','BtnHighlight':'255 255 255','BtnShadow':'160 160 160','BtnText':'0 0 0','CaptionText':'0 0 0','DkShadow3d':'105 105 105','GradientActiveCaption':'185 209 234','GradientInactiveCaption':'215 228 242','Highlight':'51 153 255','HotTracking':'0 102 204','InactiveCaption':'191 205 219','InactiveCaptionText':'67 78 84','InfoBk':'255 255 225','InfoText':'0 0 0','Light3d':'227 227 227','Menu':'240 240 240','MenuBar':'240 240 240','MenuText':'0 0 0','Scrollbar':'200 200 200','Window':'255 255 255','WindowFrame':'100 100 100','WindowText':'0 0 0','CaptionFont':'Segoe UI, 9'}
def theme(v):
 s=v.decode('utf16');sections=re.split(r'(?m)(?=^\[)',s);table={x.split(']')[0][1:]:x for x in sections};out=[]
 for section in sections:
  name=section.split(']')[0][1:];changed={}
  if name=='SysMetrics':changed=colors
  if name=='NonClient::Liquid':changed={'Opacity':'158','FillColor':'134 188 239','ColorizationColor':'72 144 218'}
  if name=='ContentLight::Liquid':changed={'Opacity':'252','FillColor':'255 255 255'}
  if name=='ContentDark::Liquid':changed={'Opacity':'225'}
  if name.startswith('Window.Caption'):changed={'ContentAlignment':'Left','TextColor':'10 25 40'}
  if name=='Window.Dialog':changed={'FillColor':'240 240 240'}
  if name and 'ContentLight::'+name in table:section=table['ContentLight::'+name].replace('[ContentLight::','[',1)
  if 'Pushbutton' in name and 'Dark' not in name:
   changed={'BorderColor':'112 112 112','FillColor':'232 236 240','TextColor':'0 0 0'} if '(' not in name or 'Normal' in name else {}
  for k,val in changed.items():section=re.sub('(?im)^'+k+r' = [^\r\n]+',k+' = '+val,section)
  section=re.sub(r'(?im)^TransitionDurations = [^\r\n]+\r?\n','',section)
  out.append(lighten(section))
 out=''.join(out).encode('utf16');assert len(out)<=len(v),(len(out),len(v));return out.ljust(len(v),b'\x00')
def gloss(raw,k):
 off,w,h=struct.unpack_from('<Iii',raw);hh=h//8;im=Image.frombytes('RGBA',(w,h),raw[off:],'raw','BGRA',0,-1);close='CLOSE' in k
 for i in range(8):
  y0=i*hh
  for y in range(hh):
   for x in range(w):
    r,g,bl,a=im.getpixel((x,y0+y));
    if not a:continue
    if min(r,g,bl)>200 and max(r,g,bl)-min(r,g,bl)<30:continue
    base=([195,44,24] if i%4==0 else [241,60,16]) if close else ([57,121,186] if i%4==0 else [27,170,238]);t=(.56-.32*y/10) if y<10 else .02+.21*(y-10)/11
    if i%4==2:t-=.19
    if i%4==3:base=[143,169,190]
    if x in [0,w-1] or y in [0,hh-1]:t=-.36
    elif x in [1,w-2] or y==1:t=.62
    im.putpixel((x,y0+y),tuple(max(0,min(255,int(z+(255-z)*t if t>=0 else z*(1+t)))) for z in base)+(a,))
 return raw[:off]+im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes('raw','BGRA')
for r in p.DIRECTORY_ENTRY_RESOURCE.entries:
 for e in r.directory.entries:
  k=str(e.name);a=e.directory.entries[0].data.struct;v=p.get_data(a.OffsetToData,a.Size);pos=p.get_offset_from_rva(a.OffsetToData)
  if str(r.name)=='TEXTFILE' and len(v)>100000:v=theme(v)
  elif k in ['NORMAL_'+s+'BUTTON_BMP' for s in ['MIN','MAX','CLOSE','RESTORE']]:v=gloss(v,k)
  elif r.id==2:v=paint(v,k)
  else:continue
  assert len(v)==a.Size;b[pos:pos+len(v)]=v
open('glass.msstyles','wb').write(b)
