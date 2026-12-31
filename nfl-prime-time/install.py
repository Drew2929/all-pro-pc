"""Puts NFL Prime Time into YOUR OWN copy of "All Pro Football 2K8: Legacy Edition - Early Access v0.8.0".

    python install.py "C:\\Games\\NFL Prime Time"

Options:
    --check       only says whether the folder fits, changes nothing
    --no-sliders  keep your own gameplay sliders
    --video       also use Drew's graphics settings (made for a Radeon RX 9070 XT)

Every file that is changed or replaced is first copied to _before_prime_time in that folder.
Neither the game nor the base mod is included: changes.json holds only line numbers and Prime Time's own lines.
"""
import argparse, hashlib, json, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()


def plan(root):
    """The new contents of the base mod's files, and what does not fit."""
    todo, done, bad = {}, 0, []
    for name, c in json.loads((HERE / 'changes.json').read_text(encoding='utf-8'))['files'].items():
        p = root / name
        if not p.is_file():
            bad.append(f'{name}: not there'); continue
        raw = p.read_bytes(); crlf = b'\r\n' in raw; text = raw.replace(b'\r\n', b'\n')
        if sha(text) == c['after']:
            done += 1; continue
        if sha(text) != c['before']:
            bad.append(f'{name}: not the v0.8.0 file (another version, or already changed)'); continue
        lines = text.decode(c['encoding']).split('\n')
        for o in reversed(c['ops']):
            lines[o['line'] - 1:o['line'] - 1 + o['remove']] = o['add']
        new = '\n'.join(lines).encode(c['encoding'])
        if sha(new) != c['after']:
            bad.append(f'{name}: the change did not come out right'); continue
        todo[p] = new.replace(b'\n', b'\r\n') if crlf else new
    return todo, done, bad


def merge(p, wanted, split):
    """Sets the names in `wanted` in a settings file and leaves the rest alone."""
    left, out = dict(wanted), []
    for l in p.read_text(encoding='utf-8').splitlines() if p.is_file() else []:
        k = l.split(split, 1)[0].strip()
        out.append(left.pop(k) if k in left and not l.startswith('#') else l)
    return ('\n'.join(out + list(left.values())) + '\n').encode('utf-8')


def settings(name, split):
    return {l.split(split, 1)[0].strip(): l for l in (HERE / 'settings' / name).read_text(encoding='utf-8').splitlines() if l.strip() and l[0] != '#'}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('folder'); a.add_argument('--check', action='store_true'); a.add_argument('--no-sliders', action='store_true'); a.add_argument('--video', action='store_true')
    a = a.parse_args(); root = Path(a.folder).resolve()
    if not (root / 'source' / 'CMakeLists.txt').is_file():
        sys.exit(f'{root} is not a Legacy Edition folder (source\\CMakeLists.txt is missing).')
    todo, done, bad = plan(root)
    if bad:
        sys.exit('Nothing was changed. These files do not fit:\n  ' + '\n  '.join(bad) + '\nUse a freshly extracted Legacy Edition v0.8.0.')
    print(f'{len(todo)} files to change, {done} already done.')
    if a.check:
        return
    for p in (HERE / 'files').rglob('*'):
        if p.is_file(): todo[root / p.relative_to(HERE / 'files')] = p.read_bytes()
    for p in (HERE.parent / 'franchise').iterdir():
        if p.is_file(): todo[root / 'franchise' / p.name] = p.read_bytes()
    todo[root / 'build_prime_time.ps1'] = (HERE / 'build_prime_time.ps1').read_bytes()
    todo[root / 'assets' / 'legacy_loading.png'] = (HERE / 'loading.png').read_bytes()  # the name the game looks for
    b = root / 'bin'
    hair = b / 'hair_styles.txt'; have = hair.read_text(encoding='utf-8').splitlines() if hair.is_file() else []
    more = [l for l in (HERE / 'settings' / 'hair_styles.txt').read_text(encoding='utf-8').splitlines() if l and l not in have]
    if more: todo[hair] = ('\n'.join(have + more) + '\n').encode('utf-8')
    if not a.no_sliders: todo[b / 'sliders.txt'] = merge(b / 'sliders.txt', settings('sliders.txt', ' '), ' ')
    if a.video: todo[b / 'video.toml'] = merge(b / 'video.toml', settings('video.toml', '='), '=')
    keep = root / '_before_prime_time'
    for p, new in todo.items():
        if p.is_file():
            if p.read_bytes() == new: continue
            old = keep / p.relative_to(root)
            if not old.exists():
                old.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, old)
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(new)
    print(f'NFL Prime Time is in {root}.\nNext: put your own game files (default.xex, 0A, 0B, 1A, 1B) in its assets folder and run build_prime_time.ps1 there.')


if __name__ == '__main__':
    main()
