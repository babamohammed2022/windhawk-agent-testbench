import struct as s
b=open('Pane7/SystemResources/shell32.dll','rb').read()[352:]
def entries(i):
 i&=0x7fffffff;return dict(s.unpack_from('<II',b,i+16+j*8) for j in range(sum(s.unpack_from('<HH',b,i+12))))
def get(t,k):
 off=next(iter(entries(entries(entries(0)[t])[k]).values()));a,n=s.unpack_from('<II',b,off);return b[a-416:a-416+n]
