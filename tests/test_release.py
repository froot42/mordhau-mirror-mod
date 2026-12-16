"""Verify what players receive on each platform."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.package_release import package
from src import build


class TestRelease(unittest.TestCase):
    def test_archive_contents_and_checksums(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            package(output)
            sums = (output / 'SHA256SUMS.txt').read_text().splitlines()
            self.assertEqual(len(sums), 2)
            common = {'README.md', 'dist/MirrorMod.pak', 'dist/manifest.json'}
            platforms = {
                'Windows': {'Install.bat', 'Uninstall.bat', 'install.ps1'},
                'macOS': {'Install.command', 'Uninstall.command', 'Debug.command', 'install.py', 'debug.py'},
            }
            for platform, scripts in platforms.items():
                with self.subTest(platform=platform):
                    path = output / f'MirrorMod-{build.VERSION}-{platform}.zip'
                    self.assertIn(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}', sums)
                    with ZipFile(path) as archive:
                        self.assertCountEqual(archive.namelist(), [f'MirrorMod/{p}' for p in common | scripts])
                        self.assertEqual(archive.read('MirrorMod/dist/MirrorMod.pak'),
                                         (build.DIST / 'MirrorMod.pak').read_bytes())
                        for info in archive.infolist():
                            if info.filename.endswith('.command'):
                                self.assertTrue((info.external_attr >> 16) & 0o111)
                                self.assertNotIn(b'\r', archive.read(info))
