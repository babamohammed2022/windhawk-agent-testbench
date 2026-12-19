import xml.etree.ElementTree as E
from PIL import Image
import os,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
os.chdir(os.path.dirname(os.path.abspath(__file__)))
t=E.parse(root/'Themes/Windows Vista Aero.xaml');D={i.get('{http://schemas.microsoft.com/winfx/2006/xaml}Key'):i for i in t.getroot()};f=open('../bin/theme.h','w');print('#define BH',D['TaskbarHeight'].text,file=f)
def color(c):return [0]*4 if c=='Transparent' else list(bytes.fromhex(c[1:]))
for name in ['TaskbarBackground','TaskButtonBackground','TaskButtonBackgroundHover','TaskButtonBackgroundActive']:
 g=D[name];st=[(float(i.get('Offset')),color(i.get('Color'))) for i in g if i.get('Color')];print('static const unsigned '+name+'[]={',file=f)
 for y in range(30):
  x=y/(26 if name=='TaskbarBackground' else 27);a,b=st[0];c,d=st[-1]
  for p,q in st:
   if p<=x:a,b=p,q
   else:c,d=p,q;break
  z=min(1,max(0,(x-a)/(c-a or 1)));print('0x'+bytes(round(u+(v-u)*z) for u,v in zip(b,d)).hex()+',',file=f)
 print('};',file=f)
im=Image.open(root/'Resources/startvistabuttonbot.png').convert('RGBA');print('static const unsigned orb[]={',file=f)
for r,g,b,a in im.getdata():print('0x%02x%02x%02x%02x,'%(a,r,g,b),file=f)
print('};',file=f)
