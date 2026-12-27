"""Emulator choices saved in knulli.conf keep working after an emulator leaves the
menus, with no way to see them. This clears those, so the default is used.
   choices.py clear <knulli.conf> <es_systems.cfg> <file to keep the old lines in>
   choices.py restore <knulli.conf> <file with the old lines>
Back to our defaults: every emulator setting saved in the menus, or by an emulator itself,
is moved to a backup folder. Wi-Fi, accounts, controls, saves and games are left alone.
   choices.py reset <knulli.conf> <es_systems.cfg> <configs folder> <backup folder>
   choices.py unreset <knulli.conf> <configs folder> <backup folder>"""
import glob, os, re, shutil, sys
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


# Everything before the "=": system, then maybe a game or folder, then the setting.
SETTING = re.compile(r'([\w-]+?)(?:-renderer)?(?:(?:\.folder)?\[".*"\](?:-renderer)?)?\.([\w.-]+)=')
# "All systems" settings that would override our per-system ones.
GLOBAL = set("""powermode cpuboost gpuboost ratio smooth shaderset integerscale integeroverscale integerscaleaxis
    video_threaded vsync gpusync gfxbackend videomode runahead secondinstance preemptiveframes video_frame_delay_auto
    audio_latency rewind bezel bezel_stretch""".split())
# Not emulators, so their settings stay.
APPS = {'sh', 'pygame', 'moonlight'}
# Settings the emulators save themselves, including for single games. Button layouts are not in here.
FILES = ('flycast/emu.cfg', 'ppsspp/PSP/SYSTEM/*ppsspp.ini', 'mupen64/mupen64plus.cfg', 'retroarch/retroarchcustom.cfg',
         'retroarch/cores/retroarch-core-options.cfg', 'retroarch/config/*/*.cfg', 'retroarch/config/*/*.opt')
# Games that need their own setting, found by testing on the console.
GAMES = ('dreamcast["18 Wheeler - American Pro Trucker (USA).chd"].flycast_sh4clock=100',)


def reset(conf, systems, configs, backup):
    ours = {s.findtext('name') for s in ET.parse(systems).getroot().iter('system')
            if {e.get('name') for e in s.iter('emulator')} - APPS}
    lines = load(conf)
    drop = [l for l in lines if (m := SETTING.match(l)) and (
        m[1] in ours or (m[1] == 'global' and m[2] in GLOBAL) or (l.startswith('system.cpu.maxfreq=') and l.split('=')[1]))]
    # The backup is complete before anything is taken away.
    os.makedirs(backup, exist_ok=True)
    kept = os.path.join(backup, 'settings')
    old = load(kept) if os.path.exists(kept) else []
    with open(kept, 'a', encoding='utf-8', errors='surrogateescape') as f:
        f.writelines(l + '\n' for l in drop if l not in old)
        f.flush()
        os.fsync(f.fileno())
    save(conf, [l for l in lines if l not in drop] + list(GAMES))
    count = 0
    for pattern in FILES:
        for path in glob.glob(os.path.join(configs, pattern)):
            to = os.path.join(backup, 'configs', os.path.relpath(path, configs))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            os.replace(path, to)
            count += 1
    open(os.path.join(backup, 'done'), 'w').close()
    print(f'Cleared {len(drop)} saved emulator settings and {count} emulator settings files.')


def unreset(conf, configs, backup):
    kept = os.path.join(backup, 'settings')
    old = load(kept) if os.path.exists(kept) else []
    key = lambda l: m[0] if (m := SETTING.match(l)) else l
    replaced = {key(l) for l in old} | {key(l) for l in GAMES}
    save(conf, [l for l in load(conf) if key(l) not in replaced] + old)
    top = os.path.join(backup, 'configs')
    for folder, _, names in os.walk(top):
        for name in names:
            to = os.path.join(configs, os.path.relpath(os.path.join(folder, name), top))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            os.replace(os.path.join(folder, name), to)
    shutil.rmtree(backup)


if __name__ == '__main__':
    {'clear': clear, 'restore': restore, 'reset': reset, 'unreset': unreset}[sys.argv[1]](*sys.argv[2:])
