"""Show EmoteMirror diagnostics from the local CrossOver bottle."""
import argparse
from pathlib import Path
import time

from build import MOD_NAME, VERSION
from install import BOTTLE, GAME, INI, LINE, PAK


def report(bottle):
    target = bottle / GAME / 'Content/CustomPaks' / PAK.name
    if not target.is_file() or target.read_bytes() != PAK.read_bytes():
        print(f'{MOD_NAME} {VERSION} is not installed. Quit Mordhau and run Install.command.')
    else:
        print(f'Installed package matches {MOD_NAME} {VERSION}.')
    ini = bottle / INI
    if not ini.is_file() or LINE not in ini.read_bytes().splitlines():
        print('Missing AutoLoader registration. Run Install.command.')


def events(path, watch):
    # Mordhau rotates the log on launch. Track replacement and truncation.
    marker = MOD_NAME.encode('ascii')
    pos, identity = 0, None
    while True:
        try:
            with path.open('rb') as log:
                stat = path.stat()
                if identity != stat.st_ino or stat.st_size < pos:
                    identity, pos = stat.st_ino, 0
                    yield '--- Mordhau session ---'
                log.seek(pos)
                for data in log:
                    if watch and not data.endswith(b'\n'):
                        break
                    pos += len(data)
                    if marker in data:
                        yield data.decode(errors='replace').strip()
                    elif b'LogLoad: LoadMap:' in data:
                        yield '--- Loading map ---'
        except FileNotFoundError:
            if not watch:
                yield 'No Mordhau.log found.'
        if not watch:
            return
        time.sleep(0.5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bottle', type=Path, default=BOTTLE)
    parser.add_argument('--watch', action='store_true')
    args = parser.parse_args()
    report(args.bottle)
    if args.watch:
        print('Watching Mordhau.log. Press Ctrl+C to stop.')
    try:
        for line in events((args.bottle / INI).parents[2] / 'Logs/Mordhau.log', args.watch):
            print(line, flush=True)
    except KeyboardInterrupt:
        pass
