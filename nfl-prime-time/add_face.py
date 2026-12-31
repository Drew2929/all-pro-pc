"""Gives a player a face picture of your own.

    python add_face.py "C:\\Games\\NFL Prime Time" "First Last" face.png [--tone 0-5]

face.png is a finished face map: the whole face laid out flat in a square, 1024 x 1024, the way the game's own heads use it.
An ordinary photo will not line up. --tone also sets the color of his arms and legs (0 to 5); without it they stay as they are.
Doing it again for the same name replaces his picture. Needs Pillow and xxhash:  python -m pip install Pillow xxhash
Use only pictures you are allowed to use.
"""
import argparse, sys
from pathlib import Path


def code(n):
    """The name the game looks for: the fingerprint of the marker page that src/nfl2k5_faces.cpp writes for face number n."""
    import xxhash
    page = bytearray(4096); page[:19] = b'APF NFL 2K5 face v1'; page[32:36] = n.to_bytes(4, 'little')
    return '%016X' % xxhash.xxh3_64_intdigest(bytes(page), 18 | 512 << 8 | 512 << 24)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('folder'); a.add_argument('player'); a.add_argument('picture'); a.add_argument('--tone', type=int, default=-1, choices=range(-1, 6), metavar='0-5')
    a = a.parse_args(); packs = Path(a.folder) / 'bin' / 'textures' / 'packs'
    if not packs.is_dir(): sys.exit(f'{packs} was not found. Give the folder that NFL Prime Time is installed in.')
    name = ' '.join(a.player.split())
    if ' ' not in name: sys.exit('Give the first and the last name, as the roster has them.')
    from PIL import Image
    im = Image.open(a.picture).convert('RGB')
    if im.width != im.height: sys.exit(f'The picture is {im.width} x {im.height}. It must be a square.')
    d = packs / 'Real Faces'; d.mkdir(exist_ok=True); names = d / 'names.txt'
    rows = [l.split(None, 3) for l in names.read_text(encoding='utf-8').splitlines() if l.strip()] if names.is_file() else []
    mine = [r for r in rows if r[3].strip().lower() == name.lower()]
    n = int(mine[0][0]) if mine else max([int(r[0]) for r in rows], default=0) + 1
    if n > 9999: sys.exit('There is no number left.')
    if mine: mine[0][1] = str(a.tone)
    else: rows.append([str(n), str(a.tone), '-1', name])
    f = d / f'{code(n)}_{n:04d}.png'
    im.resize((1024, 1024), Image.LANCZOS).save(f); Path(str(f) + '.hires').touch()
    names.write_text(''.join(' '.join(r) + '\n' for r in rows), encoding='utf-8')
    print(f'{name} has face {n}: {f.name}')


if __name__ == '__main__':
    main()
