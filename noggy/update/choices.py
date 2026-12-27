"""Emulator choices saved in knulli.conf keep working after an emulator leaves the
menus, with no way to see them. This clears those, so the default is used.
   choices.py clear <knulli.conf> <es_systems.cfg> <file to keep the old lines in>
   choices.py restore <knulli.conf> <file with the old lines>"""
import os, re, shutil, sys
import xml.etree.ElementTree as ET

KEY = re.compile(r'([\w-]+)((?:\[".*"\])?)\.(emulator|core)=(.*)$')


def load(path):
    with open(path, encoding='utf-8', errors='surrogateescape') as f:
        return f.read().splitlines()


def save(path, lines):
    tmp = path + '.noggy-tmp'
    with open(tmp, 'w', encoding='utf-8', errors='surrogateescape') as f:
        f.write('\n'.join(lines) + '\n')
        f.flush()
        os.fsync(f.fileno())
    shutil.copymode(path, tmp)
    os.replace(tmp, path)


def clear(conf, systems, kept):
    offered = {s.findtext('name'): {(e.get('name'), c.text) for e in s.iter('emulator') for c in e.iter('core')}
               for s in ET.parse(systems).getroot().iter('system')}
    lines, picks = load(conf), {}
    for line in lines:
        m = KEY.match(line)
        if m and m[1] in offered and m[4].strip() not in ('', 'auto'):
            picks.setdefault((m[1], m[2]), {})[m[3]] = m[4].strip()
    # A pick on its own (say, a core for one game) goes with the other half of the system's pick.
    gone = set()
    for (system, game), pick in picks.items():
        whole = {**picks.get((system, ''), {}), **pick}
        if not any(whole.get('emulator', e) == e and whole.get('core', c) == c for e, c in offered[system]):
            gone.add((system, game))
    drop = [l for l in lines if (m := KEY.match(l)) and (m[1], m[2]) in gone]
    if drop:
        old = load(kept) if os.path.exists(kept) else []
        with open(kept, 'a', encoding='utf-8', errors='surrogateescape') as f:
            f.writelines(l + '\n' for l in drop if l not in old)
        save(conf, [l for l in lines if l not in drop])
        for system, game in sorted(gone):
            print(f'Now automatic: {system} {game[2:-2]}'.rstrip())


def restore(conf, kept):
    lines = load(conf)
    have = {l.split('=')[0] for l in lines}
    save(conf, lines + [l for l in load(kept) if l.split('=')[0] not in have])
    os.remove(kept)


if __name__ == '__main__':
    {'clear': clear, 'restore': restore}[sys.argv[1]](*sys.argv[2:])
