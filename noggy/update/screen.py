"""Shows the progress of a NoGGy script on the console's screen.
   screen.py <title> <text file to follow> <file that appears when finished>
Only a viewer: if it can't start, the script it follows carries on without it."""
import ctypes as C, os, sys, time

TITLE, TEXT, DONE = sys.argv[1:4]
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../themes/es-theme-noggy-xp/fonts')
PARENT = os.getppid()
W, H, LINE, ROWS = 1280, 720, 34, 14
WHITE, GREY, GREEN, RED, YELLOW = (255, 255, 255), (170, 170, 170), (120, 230, 100), (255, 110, 90), (255, 215, 80)
SDL, TTF = C.CDLL('libSDL2-2.0.so.0'), C.CDLL('libSDL2_ttf-2.0.so.0')
P, I = C.c_void_p, C.c_int


class Rect(C.Structure):
    _fields_ = [('x', I), ('y', I), ('w', I), ('h', I)]


class Color(C.Structure):
    _fields_ = [(n, C.c_uint8) for n in 'rgba']


def f(lib, name, res, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = res, args
    return fn


init = f(SDL, 'SDL_Init', I, C.c_uint32)
error = f(SDL, 'SDL_GetError', C.c_char_p)
window = f(SDL, 'SDL_CreateWindow', P, C.c_char_p, I, I, I, I, C.c_uint32)
renderer = f(SDL, 'SDL_CreateRenderer', P, P, I, C.c_uint32)
logical = f(SDL, 'SDL_RenderSetLogicalSize', I, P, I, I)
color = f(SDL, 'SDL_SetRenderDrawColor', I, P, *[C.c_uint8] * 4)
fill = f(SDL, 'SDL_RenderFillRect', I, P, C.POINTER(Rect))
texture = f(SDL, 'SDL_CreateTextureFromSurface', P, P, P)
copy = f(SDL, 'SDL_RenderCopy', I, P, P, P, C.POINTER(Rect))
present = f(SDL, 'SDL_RenderPresent', None, P)
free = f(SDL, 'SDL_FreeSurface', None, P)
destroy = f(SDL, 'SDL_DestroyTexture', None, P)
poll = f(SDL, 'SDL_PollEvent', I, P)
pads = f(SDL, 'SDL_NumJoysticks', I)
openpad = f(SDL, 'SDL_JoystickOpen', P, I)
openfont = f(TTF, 'TTF_OpenFont', P, C.c_char_p, I)
size = f(TTF, 'TTF_SizeUTF8', I, P, C.c_char_p, C.POINTER(I), C.POINTER(I))
blend = f(TTF, 'TTF_RenderUTF8_Blended', P, P, C.c_char_p, Color)


def need(x):
    if not x:
        sys.exit('screen: ' + error().decode())
    return x


# video + joystick; 0x1001 = fullscreen at the desktop size
if init(0x20 | 0x200) or f(TTF, 'TTF_Init', I)():
    need(0)
win = need(window(b'NoGGy', 0, 0, W, H, 0x1001 | 0x4))
r = need(renderer(win, -1, 0) or renderer(win, -1, 1))
logical(r, W, H)
f(SDL, 'SDL_ShowCursor', I, I)(0)
normal = need(openfont(os.path.join(FONTS, 'DejaVuSansCondensed.ttf').encode(), 25))
bold = need(openfont(os.path.join(FONTS, 'DejaVuSansCondensed-Bold.ttf').encode(), 25))
for n in range(pads()):
    openpad(n)


def width(s, font):
    w = I()
    size(font, s.encode(), C.byref(w), None)
    return w.value


def box(x, y, w, h, c):
    color(r, *c, 255)
    fill(r, Rect(x, y, w, h))


def text(s, x, y, c, font=normal):
    if not s:
        return
    w, h = I(), I()
    size(font, s.encode(), C.byref(w), C.byref(h))
    surface = blend(font, s.encode(), Color(*c, 255))
    if surface:
        t = texture(r, surface)
        copy(r, t, None, Rect(x, y, w, h))
        destroy(t)
        free(surface)


def wrap(s, limit):
    """Split a line so it fits, breaking at spaces."""
    out, now = [], ''
    for word in s.split(' '):
        if now and width(now + ' ' + word, normal) > limit:
            out.append(now)
            now = '    ' + word
        else:
            now = now + ' ' + word if now else word
    return out + [now]


def read(path):
    try:
        with open(path, errors='replace') as fh:
            return ''.join(c for c in fh.read() if c == '\n' or c.isprintable())
    except OSError:
        return ''


def paint(s):
    return GREEN if s.startswith('OK') else RED if s.startswith('FAILED') else YELLOW if s.startswith('Note') else WHITE


event, start, ended, last = (C.c_uint32 * 32)(), time.time(), 0, None
while os.getppid() == PARENT:
    pressed = False
    while poll(event):
        pressed |= event[0] in (0x300, 0x603, 0x100)      # key, pad button, close
    how = read(DONE).strip()
    if how and not ended:
        ended, pressed = time.time(), False               # ignore anything pressed before the end
    left = (30 if how == 'restart' else 300) - (time.time() - ended) if ended else 1
    if ended and (left <= 0 or pressed and time.time() - ended > 1):
        break
    body = read(TEXT)
    lines = [(p, paint(line)) for line in body.splitlines() for p in wrap(line, W - 130)][-ROWS:]
    ok = '\nFAILED' not in '\n' + body
    if not how:
        n = int((time.time() - start) * 3) % 4
        foot, bar = f'Working{"." * n:<3}   {int(time.time() - start)} seconds. Please don\'t switch off.', (36, 94, 220)
    elif how == 'restart':
        foot, bar = f'FINISHED. Press any button to restart, or wait {int(left) + 1} seconds.', (50, 135, 40)
    else:
        foot, bar = ('FINISHED. ' if ok else 'IT DID NOT WORK. ') + 'Press any button to go back.', (50, 135, 40) if ok else (190, 40, 25)
    if (lines, foot) != last:
        last = lines, foot
        box(0, 0, W, H, (58, 110, 165))
        box(30, 24, W - 60, H - 48, (10, 70, 200))
        text(TITLE, 50, 34, WHITE, bold)
        box(36, 76, W - 72, H - 172, (0, 0, 0))
        for i, (s, c) in enumerate(lines):
            text(s, 56, 90 + i * LINE, c)
        box(36, H - 90, W - 72, 60, bar)
        text(foot, 56, H - 76, WHITE, bold)
        present(r)
    time.sleep(0.1)
f(SDL, 'SDL_Quit', None)()
