"""Exercise both installers in temporary game folders."""
from contextlib import redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

import install

POWERSHELL = shutil.which('powershell.exe') or shutil.which('pwsh')


@unittest.skipUnless(POWERSHELL, 'PowerShell unavailable')
class TestWindowsInstall(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.game = self.root / 'Steam Games [test]' / 'Mordhau'
        self.target = self.game / 'Mordhau/Content/CustomPaks/MirrorMod.pak'
        self.target.parent.mkdir(parents=True)
        self.loader = self.target.with_name('AutoLoaderWindowsClient.pak')
        self.loader.touch()
        self.ini = self.root / 'Mordhau/Saved/Config/WindowsClient/Game.ini'
        self.ini.parent.mkdir(parents=True)
        self.original = b'\r\n'.join([install.SECTION, b'ClientMods=/Other/Other.Other_C',
                                      b'[Mods]', install.STARTUP, 'Name=Jörg'.encode(), b''])
        self.ini.write_bytes(self.original)

    def run_installer(self, *args, error=None):
        result = subprocess.run(
            [POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
             '-File', str(Path(__file__).with_name('install.ps1')), '-GamePath', str(self.game), *args],
            env=dict(os.environ, LOCALAPPDATA=str(self.root)), capture_output=True, timeout=30)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def test_install_reinstall_and_remove(self):
        old = b'previous release'
        self.target.write_bytes(old)
        receipt = self.target.with_suffix('.pak.sha256')
        receipt.write_text(hashlib.sha256(old).hexdigest())
        self.run_installer()
        self.run_installer()
        self.assertEqual(self.target.read_bytes(), install.PAK.read_bytes())
        self.assertEqual(receipt.read_text().lower(), hashlib.sha256(self.target.read_bytes()).hexdigest())
        self.assertEqual(self.ini.read_bytes().count(install.LINE), 1)
        self.assertEqual(self.ini.with_name('Game.ini.before-MirrorMod').read_bytes(), self.original)
        extra = b'LaterChange=true\r\n'
        self.ini.write_bytes(self.ini.read_bytes() + extra)
        self.run_installer('-Remove')
        self.assertEqual(self.ini.read_bytes(), self.original + extra)
        self.assertFalse(self.target.exists())
        self.assertFalse(receipt.exists())
        self.assertTrue(self.loader.exists())

    def test_missing_loader_and_unknown_package(self):
        self.loader.unlink()
        self.run_installer(error=b'Install the ClientSide Mod AutoLoader first')
        self.assertFalse(self.target.exists())
        self.loader.touch()
        self.target.write_bytes(b'unknown')
        self.run_installer(error=b'Unrecognized package')
        self.run_installer('-Remove', error=b'Unrecognized package')
        self.assertEqual(self.ini.read_bytes(), self.original)
        self.assertEqual(self.target.read_bytes(), b'unknown')


class TestInstall(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bottle = Path(tmp.name)
        paks = self.bottle / install.GAME / 'Content/CustomPaks'
        paks.mkdir(parents=True)
        (paks / 'AutoLoaderWindowsClient.pak').touch()
        self.target = paks / 'MirrorMod.pak'
        self.receipt = paks / 'MirrorMod.pak.sha256'
        self.ini = self.bottle / install.INI
        self.ini.parent.mkdir(parents=True)
        self.original = b'\r\n'.join([install.SECTION, b'ClientMods=/Other/Other.Other_C',
                                      b'[Mods]', install.STARTUP, b''])
        self.ini.write_bytes(self.original)

    def test_install_reinstall_and_remove(self):
        with redirect_stdout(io.StringIO()):
            install.apply(self.bottle, check=True)
            self.assertFalse(self.target.exists())
            self.assertFalse(self.receipt.exists())
            self.assertEqual(self.ini.read_bytes(), self.original)
            install.apply(self.bottle)
            install.apply(self.bottle)
            self.assertEqual(self.target.read_bytes(), install.PAK.read_bytes())
            self.assertEqual(self.receipt.read_text(), hashlib.sha256(self.target.read_bytes()).hexdigest())
            self.assertEqual(self.ini.read_bytes().count(install.LINE), 1)
            self.assertEqual(self.ini.with_name('Game.ini.before-MirrorMod').read_bytes(), self.original)
            extra = b'LaterChange=true\r\n'
            self.ini.write_bytes(self.ini.read_bytes() + extra)
            install.apply(self.bottle, remove=True)
            self.assertFalse(self.target.exists())
            self.assertFalse(self.receipt.exists())
            self.assertEqual(self.ini.read_bytes(), self.original + extra)

    def test_upgrade_with_matching_receipt(self):
        self.target.write_bytes(b'previous release')
        self.receipt.write_text(hashlib.sha256(self.target.read_bytes()).hexdigest())
        with redirect_stdout(io.StringIO()):
            install.apply(self.bottle)
        self.assertEqual(self.target.read_bytes(), install.PAK.read_bytes())
        self.assertEqual(self.receipt.read_text(), hashlib.sha256(self.target.read_bytes()).hexdigest())

    def test_unknown_package_is_preserved(self):
        self.target.write_bytes(b'unknown')
        for remove in (False, True):
            with self.assertRaisesRegex(ValueError, 'Unrecognized package'):
                install.apply(self.bottle, remove=remove)
            self.assertEqual(self.ini.read_bytes(), self.original)
            self.assertEqual(self.target.read_bytes(), b'unknown')
