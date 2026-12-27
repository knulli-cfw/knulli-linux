"""Everything that talks to the internet: finding videos, and keeping yt-dlp current."""
import hashlib, json, os, re, shutil, sys, time, urllib.request, zipfile

HOME = os.environ.get('YT_HOME') or os.path.dirname(os.path.abspath(__file__))
LIBS = os.path.join(HOME, 'libs')
WHEELS = os.path.join(HOME, 'wheels')
CURRENT = os.path.join(LIBS, 'current.json')
DENO = os.path.join(LIBS, 'deno')
PYPI = 'https://pypi.org/pypi'
CHECK_EVERY = 3 * 86400


def _read(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, data):
    with open(path + '.new', 'w') as f:
        json.dump(data, f)
    os.replace(path + '.new', path)


def _unpack(wheels, name):
    """Unpack wheels into libs/<name>, all or nothing."""
    dest, tmp = os.path.join(LIBS, name), os.path.join(LIBS, name + '.new')
    shutil.rmtree(tmp, ignore_errors=True)
    for w in wheels:
        with zipfile.ZipFile(w) as z:
            z.extractall(tmp)
    import compileall
    compileall.compile_dir(tmp, quiet=2, stripdir=tmp, prependdir=dest)
    shutil.rmtree(dest, ignore_errors=True)
    os.rename(tmp, dest)
    return name


def _release(package, version=None):
    url = f'{PYPI}/{package}/{version}/json' if version else f'{PYPI}/{package}/json'
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)


def _download(release, match, status=None):
    """Fetch one file of a PyPI release and check it against PyPI's checksum."""
    f = next(u for u in release['urls'] if match in u['filename'] and u['filename'].endswith('.whl'))
    path = os.path.join(LIBS, os.path.basename(f['filename']) + '.part')
    digest, done = hashlib.sha256(), 0
    with urllib.request.urlopen(f['url'], timeout=30) as r, open(path, 'wb') as out:
        while chunk := r.read(1 << 18):
            out.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if status:
                status(done * 100 // f['size'])
    if digest.hexdigest() != f['digests']['sha256']:
        os.remove(path)
        raise RuntimeError('The download was damaged. Please try again.')
    return path


def certificates():
    # Knulli has its own certificates; only fall back to ours if it doesn't.
    import ssl
    if not ssl.create_default_context().cert_store_stats()['x509_ca']:
        import certifi
        os.environ['SSL_CERT_FILE'] = certifi.where()


def prepare(status):
    """Make yt-dlp importable. The first run unpacks it and fetches its JavaScript engine."""
    os.makedirs(LIBS, exist_ok=True)
    cur = _read(CURRENT, {})
    if not cur.get('dir') or not os.path.isdir(os.path.join(LIBS, cur['dir'])):
        status('Setting up for the first time. This takes a minute...')
        wheels = sorted(os.path.join(WHEELS, w) for w in os.listdir(WHEELS) if w.endswith('.whl'))
        version = next(re.match(r'yt_dlp-([\d.]+)-', os.path.basename(w))[1] for w in wheels if os.path.basename(w).startswith('yt_dlp-'))
        cur = {'dir': _unpack(wheels, 'yt-' + version), 'version': version, 'checked': 0}
        _write(CURRENT, cur)
    sys.path.insert(0, os.path.join(LIBS, cur['dir']))
    certificates()
    if not os.path.exists(DENO):
        status('Getting one more part (about 40 MB)...')
        whl = _download(_release('deno'), 'aarch64', lambda p: status(f'Getting one more part (about 40 MB)... {p}%'))
        with zipfile.ZipFile(whl) as z:
            name = next(n for n in z.namelist() if n.endswith('/deno'))
            with z.open(name) as src, open(DENO + '.new', 'wb') as out:
                shutil.copyfileobj(src, out)
        os.chmod(DENO + '.new', 0o755)
        os.rename(DENO + '.new', DENO)
        os.remove(whl)
    status('Starting...')
    import yt_dlp  # noqa: F401  slow to load, so do it here


def update(force=False):
    """YouTube changes often, so fetch new yt-dlp versions. Used from the next start."""
    cur = _read(CURRENT, {})
    if not force and time.time() - cur.get('checked', 0) < CHECK_EVERY:
        return None
    rel = _release('yt-dlp')
    version = rel['info']['version']
    if version != cur['version']:
        ejs = next(m[1] for d in rel['info']['requires_dist'] if (m := re.match(r'yt-dlp-ejs==([\d.]+)', d)))
        files = [_download(rel, 'py3-none-any'), _download(_release('yt-dlp-ejs', ejs), 'py3-none-any')]
        old = cur['dir']
        extra = [os.path.join(WHEELS, w) for w in os.listdir(WHEELS) if not w.startswith('yt_dlp')]
        cur = {'dir': _unpack(files + extra, 'yt-' + version), 'version': version}
        for f in files:
            os.remove(f)
        for d in os.listdir(LIBS):   # keep the one in use, drop older ones
            if d.startswith('yt-') and d not in (old, cur['dir']):
                shutil.rmtree(os.path.join(LIBS, d), ignore_errors=True)
        cur['checked'] = time.time()
        _write(CURRENT, cur)
        return version
    cur['checked'] = time.time()
    _write(CURRENT, cur)
    return None


def _ydl(**extra):
    import yt_dlp
    return yt_dlp.YoutubeDL({'quiet': True, 'noprogress': True, 'cachedir': os.path.join(LIBS, 'cache'),
                             'js_runtimes': {'deno': {'path': DENO}}, 'socket_timeout': 20, **extra})


def search(text, count=20):
    with _ydl(extract_flat=True) as y:
        found = y.extract_info(f'ytsearch{count}:{text}', download=False)
    return [{'id': e['id'], 'title': e.get('title') or '?', 'by': e.get('channel') or e.get('uploader') or '',
             'secs': int(e.get('duration') or 0)} for e in found['entries'] or [] if e and len(e.get('id', '')) == 11]


def resolve(video, height):
    """Get addresses mpv can open. H.264 only: the chip has to decode it in software."""
    fmt = (f'bv[vcodec^=avc1][height<={height}][fps<=30]+ba[acodec^=mp4a]/bv[vcodec^=avc1][height<={height}]+ba/'
           f'b[vcodec^=avc1][height<={height}]/b[height<={height}]/bv[height<={height}]+ba/w')
    with _ydl(format=fmt) as y:
        info = y.extract_info('https://www.youtube.com/watch?v=' + video['id'], download=False)
    parts = info.get('requested_formats') or [info]
    return {'title': video['title'], 'video': parts[0]['url'], 'audio': parts[1]['url'] if len(parts) > 1 else None,
            'agent': parts[0].get('http_headers', {}).get('User-Agent', ''), 'height': parts[0].get('height')}
