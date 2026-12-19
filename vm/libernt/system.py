"""Combine a pinned LiberNT disk image and a clean data VHD without mounting either."""
import argparse, hashlib, os, struct, tempfile, zipfile
from pathlib import Path
import lab

ZIP = '059d153ae68415503461fe171725b32c62b5bd6e1da68ce7142240c7f348fba0'
RAW = '0724f3036c6b6313f4dd32fa466a4aebfe9f2b223765c88a260a8fdf127cf400'
BASE = 1024**3


def copy(src, dst, length):
    h = hashlib.sha256()
    while length:
        chunk = src.read(min(length, 1024**2))
        if not chunk:
            raise ValueError('Truncated input')
        h.update(chunk)
        if dst:
            dst.write(chunk)
        length -= len(chunk)
    return h.hexdigest()


def combine(archive, data, dest):
    lab.validate(data)
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        temp = Path(td)/'boot.vhd'
        with archive.open('rb') as z, temp.open('x+b') as out:
            if archive.stat().st_size != 242101830 or copy(z,None,242101830)!=ZIP:
                raise ValueError('Use the pinned amd64 IMG zip, not the BootCD')
            z.seek(0)
            with zipfile.ZipFile(z) as bundle, bundle.open('ReactOS.img') as src:
                if copy(src,out,BASE)!=RAW:
                    raise ValueError('Unexpected OS image')
            with data.open('rb') as src:
                copy(src,out,lab.SIZE)
            track = 16*63*512
            padded = ((BASE+lab.SIZE+track-1)//track)*track
            out.seek(padded)
            out.write(lab.footer(padded))
            # Keep the tested original ESP and NTFS intact. Rebase FAT32 in slot 3.
            out.seek(478)
            if out.read(16)!=bytes(16):
                raise ValueError('Slot occupied')
            lba=(BASE+lab.OFFSET)//512
            out.seek(478)
            out.write(bytes([0,254,255,255,12,254,255,255])+
                      struct.pack('<II',lba,(lab.SIZE-lab.OFFSET)//512))
            out.seek(BASE)
            out.write(bytes(512))
            pos=BASE+lab.OFFSET
            out.seek(pos+50)
            backup=struct.unpack('<H',out.read(2))[0]
            if not 0 < backup < 32:
                raise ValueError('Invalid FAT32 backup')
            for sector in (0,backup):
                out.seek(pos+sector*512+28)
                out.write(struct.pack('<I',lba))
        os.link(temp,dest)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('img_zip','data_vhd','output_vhd'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    combine(a.img_zip,a.data_vhd,a.output_vhd)
