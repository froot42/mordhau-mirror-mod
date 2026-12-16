"""Package the built mod and the files required by each installer."""
import hashlib
from pathlib import Path
import re
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from ue426 import MOD_NAME

ROOT = Path(__file__).resolve().parent
COMMON = ['README.md', f'dist/{MOD_NAME}.pak']
INSTALLERS = {
    'Windows': ['Install.bat', 'Uninstall.bat', 'install.ps1'],
    'macOS': ['Install.command', 'Uninstall.command', 'Debug.command',
              'install.py', 'debug.py', 'build.py', 'ue426.py'],
}


def package(tag):
    if not re.fullmatch(r'v[0-9][0-9A-Za-z.+-]*', tag):
        raise ValueError('Expected a version tag such as v1.0.0 or v1.0.0-beta.1')
    output = ROOT / 'release'
    output.mkdir(exist_ok=True)
    checksums = []
    for platform, files in INSTALLERS.items():
        path = output / f'{MOD_NAME}-{tag}-{platform}.zip'
        with ZipFile(path, 'w') as archive:
            for name in COMMON + files:
                # Preserve Finder launch permissions when packaging on Windows.
                info = ZipInfo(f'{MOD_NAME}/{name}')
                info.create_system = 3
                info.external_attr = (0o100755 if name.endswith('.command') else 0o100644) << 16
                source = 'README.release.md' if name == 'README.md' else name
                data = (ROOT / source).read_bytes()
                if name.endswith('.bat'):
                    data = data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
                elif name.endswith('.command'):
                    data = data.replace(b'\r\n', b'\n')
                archive.writestr(info, data, compress_type=ZIP_DEFLATED)
        checksums.append(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n')
    (output / 'SHA256SUMS.txt').write_bytes(''.join(checksums).encode('ascii'))


if __name__ == '__main__':
    package(sys.argv[1])
