import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import lab


class Disk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.disk = Path(folder.name)/'disk.vhd'
        with self.disk.open('wb') as f:
            f.seek(450)
            f.write(bytes([12]))
            f.seek(454)
            f.write(lab.struct.pack('<II',2048,lab.SIZE//512-2048))
            f.seek(510)
            f.write(b'\x55\xaa')
            f.seek(lab.SIZE)
            f.write(lab.footer(lab.SIZE))

    def test_checksum(self):
        lab.validate(self.disk)
        with self.disk.open('r+b') as f:
            f.seek(lab.SIZE+100)
            f.write(b'X')
        with self.assertRaises(ValueError):
            lab.validate(self.disk)

    def test_existing(self):
        with self.assertRaises(FileExistsError):
            lab.build(self.disk.parent,self.disk)

    def test_defaults(self):
        iso = self.disk.with_suffix('.iso')
        iso.touch()
        with self.assertRaises(ValueError):
            lab.boot(iso,self.disk)
        with patch.object(lab,'ISO_HASH',lab.hashlib.sha256(b'').hexdigest()):
            args = lab.boot(iso,self.disk)
            self.assertIn('none',args)
            self.assertIn('snapshot=on',' '.join(args))
            args = lab.boot(iso,self.disk,True,True)
            self.assertIn('-netdev',args)
            self.assertNotIn('snapshot=on',' '.join(args))

if __name__=='__main__':
    unittest.main()
