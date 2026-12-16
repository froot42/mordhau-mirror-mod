"""Bundle each installer with the tested build and the player guide."""
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from src.build import CLIENT_LINE, DIST, MOD_NAME, VERSION

ROOT = Path(__file__).resolve().parents[1]
INSTALLERS = {
    'Windows': ['Install.bat', 'Uninstall.bat', 'install.ps1'],
    'macOS': ['Install.command', 'Uninstall.command', 'Debug.command', 'install.py', 'debug.py'],
}


def package(output=ROOT / 'release'):
    manifest = DIST / 'manifest.json'
    if json.loads(manifest.read_text(encoding='ascii')) != {'version': VERSION, 'client_line': CLIENT_LINE}:
        raise ValueError('Build metadata changed. Run python -m src.build before packaging.')
    common = {
        'README.md': ROOT / 'docs/README.release.md',
        f'dist/{MOD_NAME}.pak': DIST / f'{MOD_NAME}.pak',
        'dist/manifest.json': manifest,
    }
    output.mkdir(exist_ok=True)
    checksums = []
    for platform, files in INSTALLERS.items():
        folder = ROOT / 'installers' / platform.lower()
        sources = common | {name: folder / name for name in files}
        path = output / f'{MOD_NAME}-{VERSION}-{platform}.zip'
        with ZipFile(path, 'w') as archive:
            for name, source in sources.items():
                # Preserve Finder launch permissions when packaging on Windows.
                info = ZipInfo(f'{MOD_NAME}/{name}')
                info.create_system = 3
                info.external_attr = (0o100755 if name.endswith('.command') else 0o100644) << 16
                data = source.read_bytes()
                if name.endswith('.bat'):
                    data = data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
                elif name.endswith('.command'):
                    data = data.replace(b'\r\n', b'\n')
                archive.writestr(info, data, compress_type=ZIP_DEFLATED)
        checksums.append(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n')
    (output / 'SHA256SUMS.txt').write_bytes(''.join(checksums).encode('ascii'))


if __name__ == '__main__':
    package()
