"""Install or remove MirrorMod in a Steam CrossOver bottle while Mordhau is closed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
DIST = HERE / 'dist'
if HERE.parent.name == 'installers' and not DIST.exists():
    DIST = HERE.parents[1] / 'dist'
PAK = DIST / 'MirrorMod.pak'
MOD_NAME = PAK.stem
MANIFEST = json.loads((DIST / 'manifest.json').read_text(encoding='ascii'))
VERSION = MANIFEST['version']
LINE = MANIFEST['client_line'].encode('ascii')

BOTTLE = Path.home() / 'Library/Application Support/CrossOver/Bottles/Steam'
GAME = Path('drive_c/Program Files (x86)/Steam/steamapps/common/Mordhau/Mordhau')
INI = Path('drive_c/users/crossover/AppData/Local/Mordhau/Saved/Config/WindowsClient/Game.ini')
SECTION = b'[/AutoLoader/BP_AutoLoaderActor.BP_AutoLoaderActor_C]'
STARTUP = b'ModStartupMap=/AutoLoader/ClientModNew_MainMenu.ClientModNew_MainMenu'


def edit(data, remove):
    lines = [line for line in data.splitlines(keepends=True) if line.strip() != LINE]
    if remove:
        return b''.join(lines)
    headers = [i for i, line in enumerate(lines) if line.strip() == SECTION]
    if len(headers) != 1 or STARTUP not in data.splitlines():
        raise ValueError('Expected an existing AutoLoader setup in Game.ini.')
    newline = b'\r\n' if b'\r\n' in data else b'\n'
    index = headers[0] + 1
    while index < len(lines) and lines[index].startswith(b'ClientMods='):
        index += 1
    if not lines[index - 1].endswith(b'\n'):
        lines[index - 1] += newline
    lines.insert(index, LINE + newline)
    return b''.join(lines)


def replace(target, content):
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        tmp.write(content)
    path = Path(tmp.name)
    try:
        if target.exists():
            shutil.copymode(target, path)
        os.replace(path, target)
    finally:
        path.unlink(missing_ok=True)


def apply(bottle, remove=False, check=False):
    ini = bottle / INI
    target = bottle / GAME / 'Content/CustomPaks' / PAK.name
    receipt = target.with_suffix('.pak.sha256')
    if not remove and not (target.parent / 'AutoLoaderWindowsClient.pak').is_file():
        raise ValueError('AutoLoaderWindowsClient.pak was not found in CustomPaks.')
    data = ini.read_bytes()
    new = edit(data, remove)
    content = PAK.read_bytes()
    existing = target.read_bytes() if target.exists() else None
    if existing is not None and existing != content:
        digest = hashlib.sha256(existing).hexdigest()
        if not receipt.is_file() or receipt.read_text(encoding='ascii').strip().lower() != digest:
            raise ValueError(f'Unrecognized package at {target}. Move it aside first.')
    if check:
        print('Checked paths and Game.ini. No files written.')
        return
    if not remove:
        backup = ini.with_name(f'Game.ini.before-{MOD_NAME}')
        if new != data and not backup.exists():
            shutil.copy2(ini, backup)
        if existing != content:
            replace(target, content)
        replace(receipt, hashlib.sha256(content).hexdigest().encode('ascii'))
    if new != data:
        replace(ini, new)
    if remove:
        target.unlink(missing_ok=True)
        receipt.unlink(missing_ok=True)
    print(f'{MOD_NAME} removed.' if remove else f'{MOD_NAME} {VERSION} installed. Run Debug.command to watch the log.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bottle', type=Path, default=BOTTLE)
    parser.add_argument('--remove', action='store_true')
    parser.add_argument('--check', action='store_true', help='Validate without writing files')
    args = parser.parse_args()
    try:
        apply(args.bottle, args.remove, args.check)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
