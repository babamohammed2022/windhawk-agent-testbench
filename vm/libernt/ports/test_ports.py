import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class PortTests(unittest.TestCase):
    def test_manifest(self):
        ports = json.loads((ROOT / 'ports.json').read_text())['ports']
        self.assertEqual(len({p['id'] for p in ports}), len(ports))
        for port in ports:
            self.assertTrue((ROOT / port['source']).is_file())
        self.assertEqual(next(p for p in ports if p['id'] == 'retrobarnt')['args'], ['--bench'])

    def test_glass_without_blur(self):
        cfg = json.loads((ROOT / 'seven/seven.json').read_text())
        for key in ('experimentalLiveBlur', 'dwmBlurGlassAero'):
            self.assertEqual(cfg[key], 0)
        self.assertEqual(cfg['perPixelTaskbar'], 1)
        self.assertEqual(cfg['taskbarOpacity'], 255)
        self.assertTrue(100 <= cfg['taskbarBackgroundOpacity'] < 255)


if __name__ == '__main__':
    unittest.main()
