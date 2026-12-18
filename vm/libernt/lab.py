"""Optional, standalone Linux host tools. Does not import or modify awt."""
import argparse, hashlib, json, os, struct, subprocess, tempfile, time, uuid
from pathlib import Path

SIZE = 3856 * 16 * 17 * 512  # integral CHS; QEMU vpc rounds down otherwise
OFFSET = 1048576
ISO_HASH = '16b4d9755b18ed864f1d95035de10919e7070fef477de5a2c0aa15399e891a33'


def footer(size):
    # VHD 1.0 fixed disk CHS algorithm for these two disk sizes.
    sectors = size // 512
    heads, track = (16, 17) if sectors <= 16*17*1024 else (16, 63)
    cylinders = sectors // (heads * track)
    raw = bytearray(512)
    struct.pack_into('>8sIIQI4sI4sQQHBBII16s', raw, 0, b'conectix', 2,
                     65536, 2**64-1, int(time.time())-946684800, b'qemu',
                     65536, b'Wi2k', size, size, cylinders, heads, track,
                     2, 0, uuid.uuid4().bytes)
    struct.pack_into('>I', raw, 64, ~sum(raw) & 0xffffffff)
    return raw


def validate(path):
    with path.open('rb') as f:
        if f.seek(0, 2) != SIZE + 512:
            raise ValueError('Unexpected VHD size')
        f.seek(0)
        mbr = f.read(512)
        f.seek(SIZE)
        end = bytearray(f.read())
    crc = struct.unpack_from('>I', end, 64)[0]
    end[64:68] = bytes(4)
    if (end[:8] != b'conectix' or crc != ~sum(end) & 0xffffffff or
            struct.unpack_from('>I', end, 60)[0] != 2 or
            struct.unpack_from('>Q', end, 48)[0] != SIZE or
            mbr[510:] != b'\x55\xaa' or mbr[450] != 12 or
            struct.unpack_from('<II', mbr, 454) != (2048, SIZE//512-2048)):
        raise ValueError('Invalid lab VHD footer or partition')


def mtool(tool, disk, *args, capture=False):
    return subprocess.run([tool, '-i', f'{disk}@@{OFFSET}', *args], check=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def build(src, dest, sdk=None, *, probe=False):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    entry = "go.exe" if probe else "BenchDesk.exe"
    if not (src/entry).is_file():
        raise ValueError("Missing " + entry)
    if sdk and not (sdk/'bin/g++.exe').is_file():
        raise ValueError('Invalid SDK directory')
    for root in [src] + ([sdk] if sdk else []):
        if dest.resolve().is_relative_to(root.resolve()) or any(p.is_symlink() for p in root.rglob('*')):
            raise ValueError('Use clean standalone directories, no links or nested output')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        disk = Path(tmp)/'lab.vhd'
        with disk.open('xb') as f:
            f.write(bytes(446)+bytes([0,32,33,0,12,254,255,255])+
                    struct.pack('<II',2048,SIZE//512-2048)+bytes(48)+b'\x55\xaa')
            f.truncate(SIZE)
        mtool('mformat',disk,'-F','-H','2048','-v','WHLAB','::')
        mtool('mcopy',disk,'-s',str(src),'::/BD')
        if not probe and not (src/'Lab.exe').exists():
            launcher = Path(tmp)/'Lab.exe'
            subprocess.run(['x86_64-w64-mingw32-gcc','-Os','-s','-mwindows',
                            str(Path(__file__).with_name('lab.c')),'-o',str(launcher),'-lshell32'],check=True)
            mtool('mcopy',disk,str(launcher),'::/BD/Lab.exe')
        if sdk:
            mtool('mcopy',disk,'-s',str(sdk),'::/BD/w64devkit')
        with disk.open('ab') as f:
            f.write(footer(SIZE))
        validate(disk)
        mtool('mdir',disk,'::/BD/' + entry)
        os.link(disk,dest)  # same filesystem; never overwrite an existing disk


def boot(iso, disk, persist=False, online=False):
    validate(disk)
    h = hashlib.sha256()
    with iso.open('rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''):
            h.update(chunk)
    if h.hexdigest()!=ISO_HASH:
        raise ValueError('Not the tested LiberNT x64 LiveCD')
    network = ['-netdev','user,id=n','-device','rtl8139,netdev=n,romfile='] if online else ['-nic','none']
    drive = str(disk.resolve()).replace(',',',,')
    return ['qemu-system-x86_64','-cpu','max','-m','1280','-boot','order=d',
            '-cdrom',str(iso.resolve()),'-drive',f'file={drive},format=vpc,if=ide'+
            ('' if persist else ',snapshot=on'),*network]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='command',required=True)
    for name in ('build','check','run','status'):
        cmd=commands.add_parser(name)
        cmd.add_argument('disk',type=Path)
        if name=='build':
            cmd.add_argument('benchdesk',type=Path)
            cmd.add_argument('--sdk',type=Path)
        if name=='run':
            cmd.add_argument('iso',type=Path)
            for flag in ('persist','online','dry-run'):
                cmd.add_argument('--'+flag,action='store_true')
    a=p.parse_args()
    if a.command=='build':
        build(a.benchdesk,a.disk,a.sdk)
    elif a.command=='run':
        args=boot(a.iso,a.disk,a.persist,a.online)
        if a.dry_run:
            print(json.dumps(args))
        else:
            subprocess.run(args,check=True)
    else:
        validate(a.disk)
        if a.command=='status':
            data=mtool('mtype',a.disk,'::/BD/lab-status.json',capture=True)
            print(json.dumps(json.loads(data)))
        else:
            print(json.dumps({'fixed_vhd':True,'mbr':True,'data_bytes':SIZE}))

if __name__=='__main__':
    main()
