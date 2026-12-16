"""Install or remove EmoteMirror in a Steam CrossOver bottle while Mordhau is closed."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile

from build import CLIENT_LINE, MOD_NAME, VERSION

BOTTLE = Path.home() / 'Library/Application Support/CrossOver/Bottles/Steam'
GAME = Path('drive_c/Program Files (x86)/Steam/steamapps/common/Mordhau/Mordhau')
INI = Path('drive_c/users/crossover/AppData/Local/Mordhau/Saved/Config/WindowsClient/Game.ini')
PAK = Path(__file__).parent / 'dist' / f'{MOD_NAME}.pak'
SECTION = b'[/AutoLoader/BP_AutoLoaderActor.BP_AutoLoaderActor_C]'
STARTUP = b'ModStartupMap=/AutoLoader/ClientModNew_MainMenu.ClientModNew_MainMenu'
LINE = CLIENT_LINE.encode('ascii')
PREVIOUS_BUILDS = {
    'c8b09dc7ec4c4c37f1bba4b91ceba186273f575426d65a0d96b00026b2341c72',  # EmoteMirror D10
    '8e9324744030c5d25af697ab719f03b01630708d57d76b1a90290b0550b44771',  # D10 before chat prefix
    'b9d4755a06ab6edbb04be8002a662e04069b194e4ba2cf284ba0d17a22139687',  # EmoteMirror D9
    'ec58a6e2bf6a290f34b6a202c0b1cd516404bfb70074372c6703e59262ef7ae3',  # EmoteMirror D8
    '3f1a8c9f3e4af40059deb7781f2249c4064f69e99dc0b30a01ef06b866f3575c',  # EmoteMirror D7
    'd36a8f7ca9e0a5e6ed8137336e0971d9882d1378bc95e4ce9fad4ef2464b2e6e',  # EmoteMirror D6
    'b7331f1eba5acccf8260b3195d947abcacc71beb37c07563ea9e5c7d3326663e',  # EmoteMirror D5
}
# Keep the previous name only to migrate existing AutoLoader installations.
LEGACY_NAME = 'EmoteCopy'
LEGACY_LINE = CLIENT_LINE.replace(MOD_NAME, LEGACY_NAME).encode('ascii')
LEGACY_BUILDS = {
    '62f8d8a3d044428f17cd96b1ccfff1f4d6c1d7f3e6aa2a31800ab803336220c7',  # D5
    'd65eabb78a892819b069eaa21b1c7c77f03b174b7bede60af6e7e73cc46f343e',  # D4
    'c50c192c7b8b9a92f62613d416d2c44449497ea12bf75bc413f34d4174517fed',  # D3
    'e9371014924e151971698fc3dffa08f41f9b923328a48097bb389ca9ac416b14',  # Initial
    '4cf3a0bc774287992be394d57c8e254534a6f509abe08c226b144ef766272580',  # D2
}


def edit(data, remove):
    lines = [line for line in data.splitlines(keepends=True)
             if line.strip() not in (LINE, LEGACY_LINE)]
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
    legacy = target.with_name(f'{LEGACY_NAME}.pak')
    if not remove and not (target.parent / 'AutoLoaderWindowsClient.pak').is_file():
        raise ValueError('AutoLoaderWindowsClient.pak was not found in CustomPaks.')
    data = ini.read_bytes()
    new = edit(data, remove)
    content = PAK.read_bytes()
    existing = target.read_bytes() if target.exists() else None
    if existing is not None and existing != content and hashlib.sha256(existing).hexdigest() not in PREVIOUS_BUILDS:
        raise ValueError(f'Another build exists at {target}. Move it aside first.')
    if legacy.exists() and hashlib.sha256(legacy.read_bytes()).hexdigest() not in LEGACY_BUILDS:
        raise ValueError(f'Unrecognized previous package at {legacy}. Move it aside first.')
    if check:
        print('Checked paths and Game.ini. No files written.')
        return
    if new != data:
        backup = ini.with_name(f'Game.ini.before-{MOD_NAME}')
        if not remove and not backup.exists():
            shutil.copy2(ini, backup)
    if not remove and existing != content:
        replace(target, content)
    if new != data:
        replace(ini, new)
    if legacy.exists():
        legacy.unlink()
    if remove and existing is not None:
        target.unlink()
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
