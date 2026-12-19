from pathlib import Path
import pefile
root=Path('os/PFiles/Open-Shell');f=root/'StartMenuDLL.dll';p=pefile.PE(str(f));data=bytearray(f.read_bytes());d=next(d for d in p.DIRECTORY_ENTRY_IMPORT if d.dll.lower()==b'advapi32.dll');i=p.get_offset_from_rva(d.struct.Name);data[i:i+12]=b'oscompat.dll';Path('StartMenuDLL.dll').write_bytes(data);Path('oscompat.def').write_text('EXPORTS\n'+''.join(' '+k+'=ADVAPI32.'+k+'\n' for x in d.imports if (k:=x.name.decode())!='InitiateShutdownW'))
