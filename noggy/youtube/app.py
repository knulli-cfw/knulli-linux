"""YouTube for the TrimUI Smart Pro.   app.py menu | play"""
import ctypes, glob, json, os, re, socket, subprocess, sys, threading, time
import tube

# After the first run everything is unpacked, which starts much faster than the wheel.
_unpacked = os.path.join(tube.LIBS, tube._read(tube.CURRENT, {}).get('dir') or '-')
sys.path.insert(0, _unpacked if os.path.isdir(os.path.join(_unpacked, 'sdl2')) else
                next(os.path.join(tube.WHEELS, w) for w in os.listdir(tube.WHEELS) if w.startswith('PySDL2')))
os.environ.setdefault('PYSDL2_DLL_PATH', '/usr/lib')
import sdl2
from sdl2 import sdlttf

STATE = os.path.join(tube.HOME, 'state.json')
PLAY = os.path.join(tube.HOME, 'play.json')
W, H = 1280, 720
BLUE, DARK, CREAM, WHITE, BLACK, GREY, GREEN, RED = (
    (36, 94, 220), (20, 60, 160), (236, 233, 216), (255, 255, 255), (0, 0, 0), (110, 110, 110), (60, 140, 60), (200, 40, 30))
KEYS = ['1234567890', 'qwertyuiop', 'asdfghjkl\'', 'zxcvbnm-.&']
SPECIAL = ['Space', 'Delete', 'Clear', 'Search']
ROWS = 7


class Pad:
    """Turns the controller (and a keyboard, for testing) into simple button names."""
    # Knulli swaps A/B and X/Y in its mapping unless this flag is set; these are the printed labels.
    XBOX = os.path.exists('/var/run/ports_xbox_layout.flag')
    BUTTONS = {sdl2.SDL_CONTROLLER_BUTTON_A: 'a' if XBOX else 'b', sdl2.SDL_CONTROLLER_BUTTON_B: 'b' if XBOX else 'a',
               sdl2.SDL_CONTROLLER_BUTTON_X: 'x' if XBOX else 'y', sdl2.SDL_CONTROLLER_BUTTON_Y: 'y' if XBOX else 'x',
               sdl2.SDL_CONTROLLER_BUTTON_START: 'start', sdl2.SDL_CONTROLLER_BUTTON_BACK: 'select',
               sdl2.SDL_CONTROLLER_BUTTON_GUIDE: 'menu',
               sdl2.SDL_CONTROLLER_BUTTON_LEFTSHOULDER: 'l1', sdl2.SDL_CONTROLLER_BUTTON_RIGHTSHOULDER: 'r1',
               sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP: 'up', sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN: 'down',
               sdl2.SDL_CONTROLLER_BUTTON_DPAD_LEFT: 'left', sdl2.SDL_CONTROLLER_BUTTON_DPAD_RIGHT: 'right'}
    KEYBOARD = {sdl2.SDLK_UP: 'up', sdl2.SDLK_DOWN: 'down', sdl2.SDLK_LEFT: 'left', sdl2.SDLK_RIGHT: 'right',
                sdl2.SDLK_RETURN: 'a', sdl2.SDLK_ESCAPE: 'b', sdl2.SDLK_x: 'x', sdl2.SDLK_y: 'y', sdl2.SDLK_F4: 'menu'}
    REPEAT = ('up', 'down', 'left', 'right')

    def __init__(self):
        sdl2.SDL_SetHint(b'SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS', b'1')
        sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_GAMECONTROLLER)
        self.open, self.held, self.at = {}, None, 0
        for i in range(sdl2.SDL_NumJoysticks()):
            self.add(i)

    def add(self, i):
        if sdl2.SDL_IsGameController(i):
            self.open[i] = sdl2.SDL_GameControllerOpen(i)

    def press(self, name, out):
        out.append(name)
        if name in self.REPEAT:
            self.held, self.at = name, time.time() + 0.4

    def read(self):
        out, e = [], sdl2.SDL_Event()
        while sdl2.SDL_PollEvent(ctypes.byref(e)):
            if e.type == sdl2.SDL_QUIT:
                out.append('menu')
            elif e.type == sdl2.SDL_CONTROLLERDEVICEADDED:
                self.add(e.cdevice.which)
            elif e.type == sdl2.SDL_CONTROLLERBUTTONDOWN and e.cbutton.button in self.BUTTONS:
                self.press(self.BUTTONS[e.cbutton.button], out)
            elif e.type == sdl2.SDL_KEYDOWN and e.key.keysym.sym in self.KEYBOARD and not e.key.repeat:
                self.press(self.KEYBOARD[e.key.keysym.sym], out)
            elif e.type in (sdl2.SDL_CONTROLLERBUTTONUP, sdl2.SDL_KEYUP):
                self.held = None
            elif e.type == sdl2.SDL_CONTROLLERAXISMOTION and e.caxis.axis in (0, 1):
                v, names = e.caxis.value, ('left', 'right') if e.caxis.axis == 0 else ('up', 'down')
                if abs(v) > 20000:
                    name = names[v > 0]
                    if self.held != name:
                        self.press(name, out)
                elif abs(v) < 10000 and self.held in names:
                    self.held = None
        if self.held and time.time() > self.at:
            out.append(self.held)
            self.at = time.time() + 0.09
        return out


class Screen:
    def __init__(self):
        if sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_VIDEO):
            raise RuntimeError(sdl2.SDL_GetError().decode())
        sdlttf.TTF_Init()
        self.win = sdl2.SDL_CreateWindow(b'YouTube', 0, 0, W, H, sdl2.SDL_WINDOW_SHOWN | sdl2.SDL_WINDOW_FULLSCREEN_DESKTOP)
        self.r = sdl2.SDL_CreateRenderer(self.win, -1, 0) or sdl2.SDL_CreateRenderer(self.win, -1, sdl2.SDL_RENDERER_SOFTWARE)
        if not self.r:
            raise RuntimeError(sdl2.SDL_GetError().decode())
        sdl2.SDL_RenderSetLogicalSize(self.r, W, H)
        sdl2.SDL_ShowCursor(0)
        font = os.path.join(tube.HOME, 'font.ttf').encode()
        self.fonts = {s: sdlttf.TTF_OpenFont(font, s) for s in (22, 28, 40)}
        self.cache = {}

    def box(self, x, y, w, h, c):
        sdl2.SDL_SetRenderDrawColor(self.r, *c, 255)
        sdl2.SDL_RenderFillRect(self.r, sdl2.SDL_Rect(x, y, w, h))

    def text(self, s, x, y, size=28, c=BLACK, width=None, centre=False):
        """Draw text, shortened with dots if it is wider than width."""
        s = ''.join(ch if ch.isprintable() else ' ' for ch in s)
        key = (s, size, c, width)
        if key not in self.cache:
            if len(self.cache) > 300:
                for t, _, _ in self.cache.values():
                    sdl2.SDL_DestroyTexture(t)
                self.cache.clear()
            w, h, shown, keep = ctypes.c_int(), ctypes.c_int(), s, len(s)
            sdlttf.TTF_SizeUTF8(self.fonts[size], shown.encode(), w, h)
            while width and w.value > width and keep > 1:
                keep = min(keep - 1, keep * width // w.value)
                shown = s[:keep].rstrip() + '...'
                sdlttf.TTF_SizeUTF8(self.fonts[size], shown.encode(), w, h)
            surf = sdlttf.TTF_RenderUTF8_Blended(self.fonts[size], (shown or ' ').encode(), sdl2.SDL_Color(*c))
            tex = sdl2.SDL_CreateTextureFromSurface(self.r, surf)
            sdl2.SDL_FreeSurface(surf)
            self.cache[key] = (tex, w.value, h.value)
        tex, w, h = self.cache[key]
        sdl2.SDL_RenderCopy(self.r, tex, None, sdl2.SDL_Rect(x - w // 2 if centre else x, y, w, h))

    def show(self):
        sdl2.SDL_RenderPresent(self.r)

    def close(self):
        sdl2.SDL_DestroyRenderer(self.r)
        sdl2.SDL_DestroyWindow(self.win)
        sdl2.SDL_Quit()


def friendly(e):
    s = re.sub(r'\x1b\[[\d;]*m', '', str(e))
    if re.search(r'resolve|unreachable|timed out|Errno -|Connection', s):
        return 'No internet. Check Wi-Fi in the main menu, then try again.'
    if 'not a bot' in s:
        return 'YouTube is blocking requests for now. Wait a while, then try again.'
    if 'CERTIFICATE' in s:
        return 'Secure connection failed. Check that the console\'s date is right.'
    return re.sub(r'^ERROR: |\[youtube\] [\w-]+: ', '', s)[:160]


class Menu:
    def __init__(self):
        st = tube._read(STATE, {})
        self.query, self.results = st.get('query', ''), st.get('results', [])
        self.sel, self.height, self.recent = st.get('sel', 0), st.get('height', 480), st.get('recent', [])
        self.page = 'list' if self.results else 'keys'
        self.kx, self.ky = 0, 1
        self.busy, self.error, self.done, self.next = 'Starting...', '', None, None
        self.run(lambda: tube.prepare(self.status), self.ready)

    def status(self, s):
        self.busy = s

    def ready(self, _):
        def bg():
            try:
                tube.update()
            except Exception as e:
                print('update:', e)
        threading.Thread(target=bg, daemon=True).start()

    def run(self, job, then):
        """Do something slow in the background so the screen keeps moving."""
        def work():
            try:
                self.done = (then, job(), None)
            except Exception as e:
                import traceback
                traceback.print_exc()
                self.done = (then, None, friendly(e))
        self.error = ''
        threading.Thread(target=work, daemon=True).start()

    def save(self):
        tube._write(STATE, {'query': self.query, 'results': self.results, 'sel': self.sel, 'height': self.height, 'recent': self.recent})

    def search(self):
        self.query = self.query.strip()
        if not self.query:
            return
        self.recent = ([self.query] + [r for r in self.recent if r != self.query])[:5]
        self.busy = 'Searching...'
        self.run(lambda: tube.search(self.query), self.found)

    def found(self, results):
        self.results, self.sel = results, 0
        if results:
            self.page = 'list'
        else:
            self.error = 'Nothing found. Try other words.'
        self.save()

    def play(self):
        video, height = self.results[self.sel], self.height
        self.busy = 'Loading video...'
        self.run(lambda: tube.resolve(video, height), self.resolved)

    def resolved(self, item):
        tube._write(PLAY, item)
        self.save()
        self.next = 10

    def key(self, b):
        if b == 'menu':
            self.next = 0
        elif self.busy:
            if b == 'b':
                self.next = 0
        elif self.error:
            self.error = ''
        elif b == 'y':
            self.height = {360: 480, 480: 720}.get(self.height, 360)
        elif self.page == 'keys':
            self.key_keys(b)
        else:
            self.key_list(b)

    def key_keys(self, b):
        rows = len(KEYS) + 1 + (1 if self.recent else 0)
        cols = lambda y: 10 if y < len(KEYS) else len(SPECIAL) if y == len(KEYS) else len(self.recent)
        if b in ('up', 'down'):
            old = cols(self.ky)
            self.ky = (self.ky + (1 if b == 'down' else -1)) % rows
            self.kx = min(self.kx * cols(self.ky) // old, cols(self.ky) - 1)
        elif b in ('left', 'right'):
            self.kx = (self.kx + (1 if b == 'right' else -1)) % cols(self.ky)
        elif b == 'x':
            self.query = self.query[:-1]
        elif b == 'start':
            self.search()
        elif b == 'b':
            if self.results:
                self.page = 'list'
            else:
                self.next = 0
        elif b == 'a':
            if self.ky < len(KEYS):
                self.query = (self.query + KEYS[self.ky][self.kx])[:60]
            elif self.ky == len(KEYS):
                what = SPECIAL[self.kx]
                if what == 'Space':
                    self.query += ' '
                elif what == 'Delete':
                    self.query = self.query[:-1]
                elif what == 'Clear':
                    self.query = ''
                else:
                    self.search()
            else:
                self.query = self.recent[self.kx]
                self.search()

    def key_list(self, b):
        n = len(self.results)
        step = {'up': -1, 'down': 1, 'left': -ROWS, 'l1': -ROWS, 'right': ROWS, 'r1': ROWS}.get(b)
        if step:
            self.sel = max(0, min(n - 1, self.sel + step))
        elif b in ('a', 'start'):
            self.play()
        elif b == 'x':
            self.query, self.page = '', 'keys'
        elif b == 'b':
            self.page = 'keys'

    def draw(self, s):
        s.box(0, 0, W, H, CREAM)
        s.box(0, 0, W, 64, BLUE)
        s.text('YouTube', 24, 8, 40, WHITE)
        s.text(f'Quality {self.height}p', 1080, 16, 28, WHITE)
        s.box(0, H - 48, W, 48, DARK)
        if self.page == 'keys':
            self.draw_keys(s)
            hint = 'A  Type     X  Delete     Start  Search     Y  Quality     B  Back'
        else:
            self.draw_list(s)
            hint = 'A  Play     X  New search     Y  Quality     B  Back     Menu  Quit'
        s.text('B  Quit' if self.busy else hint, 24, H - 40, 22, WHITE)
        if self.busy or self.error:
            s.box(120, 270, 1040, 150, RED if self.error else DARK)
            s.box(124, 274, 1032, 142, WHITE)
            s.text(self.error or self.busy, W // 2, 306, 28, BLACK, 1000, True)
            s.text('Press any button' if self.error else '.' * (1 + int(time.time() * 2) % 3), W // 2, 360, 28, GREY, None, True)
        s.show()

    def draw_keys(self, s):
        s.box(140, 90, 1000, 60, WHITE)
        s.text((self.query or 'What do you want to watch?') + ('_' if self.query else ''), 156, 102, 28, BLACK if self.query else GREY, 960)
        def button(x, y, w, label, on, size=28):
            s.box(x, y, w, 64, BLUE if on else WHITE)
            s.text(label, x + w // 2, y + 14, size, WHITE if on else BLACK, w - 12, True)
        for y, row in enumerate(KEYS):
            for x, ch in enumerate(row):
                button(140 + x * 100, 174 + y * 74, 92, ch, (x, y) == (self.kx, self.ky))
        for x, label in enumerate(SPECIAL):
            button(140 + x * 250, 174 + len(KEYS) * 74, 242, label, (x, len(KEYS)) == (self.kx, self.ky))
        for x, label in enumerate(self.recent):
            button(140 + x * 200, 194 + (len(KEYS) + 1) * 74, 192, label, (x, len(KEYS) + 1) == (self.kx, self.ky), 22)

    def draw_list(self, s):
        top = self.sel // ROWS * ROWS
        for i, v in enumerate(self.results[top:top + ROWS]):
            y, on = 74 + i * 84, top + i == self.sel
            s.box(16, y, W - 32, 78, BLUE if on else WHITE)
            s.text(v['title'], 32, y + 6, 28, WHITE if on else BLACK, 1080)
            s.text(v['by'], 32, y + 44, 22, WHITE if on else GREY, 1000)
            t = v['secs']
            length = (f'{t // 3600}:{t // 60 % 60:02}:{t % 60:02}' if t >= 3600 else f'{t // 60}:{t % 60:02}') if t else 'Live'
            s.text(length, 1136, y + 20, 28, WHITE if on else BLACK)

    def loop(self):
        s, pad = Screen(), Pad()
        while self.next is None:
            for b in pad.read():
                self.key(b)
            if self.done:
                then, value, err = self.done
                self.done, self.busy = None, ''
                if err:
                    self.error = err
                else:
                    then(value)
            self.draw(s)
            time.sleep(0.03)
        self.save()
        s.close()
        return self.next


def play():
    item = tube._read(PLAY, None)
    if not item:
        return 1
    sock = f'/tmp/noggy-youtube-{os.getpid()}.sock'
    cmd = [os.environ.get('YT_MPV', 'mpv'), '--fs', '--profile=fast', '--hwdec=no', '--framedrop=vo', '--cache=yes', '--demuxer-max-bytes=48MiB',
           '--demuxer-max-back-bytes=16MiB', '--ytdl=no', '--input-ipc-server=' + sock, '--osd-playing-msg=${media-title}',
           '--force-media-title=' + item['title'], '--user-agent=' + item['agent']]
    if item['audio']:
        cmd.append('--audio-file=' + item['audio'])
    started = time.time()
    p = subprocess.Popen(cmd + ['--', item['video']])
    pad, conn = Pad(), None
    actions = {'a': ['cycle', 'pause'], 'start': ['cycle', 'pause'], 'left': ['seek', -10], 'right': ['seek', 10],
               'up': ['seek', 60], 'down': ['seek', -60], 'l1': ['seek', -300], 'r1': ['seek', 300],
               'x': ['show-progress'], 'y': ['cycle-values', 'osd-level', '3', '1']}
    while p.poll() is None:
        for b in pad.read():
            command = ['quit'] if b in ('b', 'menu') else actions.get(b)
            if not command:
                continue
            try:
                if not conn:
                    conn = socket.socket(socket.AF_UNIX)
                    conn.settimeout(1)
                    conn.connect(sock)
                conn.sendall(json.dumps({'command': command}).encode() + b'\n')
                conn.setblocking(False)
                try:            # throw away replies so the pipe never fills up
                    while conn.recv(65536):
                        pass
                except BlockingIOError:
                    pass
                conn.settimeout(1)
            except OSError:
                conn = None
                if command == ['quit']:
                    p.terminate()
        time.sleep(0.03)
    print('player ended with', p.returncode, 'after', int(time.time() - started), 'seconds')
    for f in glob.glob(sock):
        os.remove(f)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(line_buffering=True)
    code = play() if sys.argv[1:] == ['play'] else Menu().loop()
    sys.stdout.flush()
    os._exit(code)   # don't wait for a download that is still running
