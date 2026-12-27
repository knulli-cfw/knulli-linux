"""Original drawings of the game systems for the desktop icons, simplified and without any maker's logo.

Every drawing fills a 192x192 square. The helpers keep light, outline and shadow the same everywhere.
"""

LINE = "#23272f"


def mix(color, f):
    """f > 0 mixes with white, f < 0 mixes with black"""
    c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    t = 255 if f > 0 else 0
    return "#" + "".join(f"{round(v + (t - v) * abs(f)):02x}" for v in c)


class Art:
    def __init__(self):
        self.defs, self.body, self.known = "", "", {}

    def fill(self, color):
        """A soft top-to-bottom gradient of a colour"""
        if color not in self.known:
            name = self.known[color] = f"g{len(self.known)}"
            self.defs += (f'<linearGradient id="{name}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{mix(color, .3)}"/>'
                          f'<stop offset=".5" stop-color="{color}"/><stop offset="1" stop-color="{mix(color, -.22)}"/></linearGradient>')
        return f"url(#{self.known[color]})"

    def raw(self, s):
        self.body += s

    def shadow(self, cx, cy, rx, ry):
        self.raw(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="#000" opacity=".42" filter="url(#sh)"/>')

    def box(self, x, y, w, h, r, c, line=None, sw=2.4, flat=False):
        self.raw(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c if flat else self.fill(c)}" '
                 f'stroke="{line or mix(c, -.55)}" stroke-width="{sw}"/>')

    def rect(self, x, y, w, h, c, r=0, o=1):
        self.raw(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}" opacity="{o}"/>')

    def path(self, d, c, line=None, sw=2.4):
        self.raw(f'<path d="{d}" fill="{self.fill(c)}" stroke="{line or mix(c, -.55)}" stroke-width="{sw}" stroke-linejoin="round"/>')

    def stroke(self, d, c, w=2, o=1):
        self.raw(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" opacity="{o}"/>')

    def dot(self, x, y, r, c, line=None):
        self.raw(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{self.fill(c)}" stroke="{line or mix(c, -.55)}" stroke-width="{max(1.2, r * .16):.1f}"/>')

    def oval(self, x, y, rx, ry, c, line=None, sw=2.4):
        self.raw(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{self.fill(c)}" stroke="{line or mix(c, -.55)}" stroke-width="{sw}"/>')

    def gloss(self, d, o=.3):
        self.raw(f'<path d="{d}" fill="#fff" opacity="{o}"/>')

    def vents(self, x, y, w, n, gap, c=LINE, sw=2.4):
        for i in range(n):
            self.stroke(f"M{x} {y + i * gap}H{x + w}", c, sw, .75)

    def slits(self, x, y, h, n, gap, c=LINE, sw=2.4):
        for i in range(n):
            self.stroke(f"M{x + i * gap} {y}V{y + h}", c, sw, .75)

    def cross(self, x, y, s, c="#2a2e36"):
        t = s * .36
        self.path(f"M{x - t} {y - s}H{x + t}V{y - t}H{x + s}V{y + t}H{x + t}V{y + s}H{x - t}V{y + t}H{x - s}V{y - t}H{x - t}Z", c, sw=1.4)

    def screen(self, x, y, w, h, c="#5fa8ea", r=2):
        self.box(x, y, w, h, r, c, "#15181d", 2)
        self.gloss(f"M{x + 1} {y + 1}H{x + w - 1}L{x + 1} {y + h * .62}Z", .3)

    def cable(self, d, c="#3a3f49"):
        self.stroke(d, "#14161a", 5.5)
        self.stroke(d, c, 3)

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 192 192"><defs>{self.defs}'
                '<filter id="sh" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="4"/></filter>'
                f'</defs>{self.body}</svg>')


# ------------------------------------------------------------------ parts

def slab(a, top, c, x0=14, x1=178, back=26, height=26, front=None):
    """A console seen from slightly above: top face, then front face. Returns (y of the front, bottom)."""
    a.shadow(96, top + 74 + height, (x1 - x0) / 2 + 2, 11)
    y = top + 70
    a.path(f"M{x0 + back * .55} {top}H{x1 - back * .55}L{x1} {y}H{x0}Z", c)
    f = front or mix(c, -.12)
    a.path(f"M{x0} {y}H{x1}V{y + height - 6}Q{x1} {y + height} {x1 - 6} {y + height}H{x0 + 6}Q{x0} {y + height} {x0} {y + height - 6}Z", f)
    a.stroke(f"M{x0 + 3} {y + 2.5}H{x1 - 3}", "#ffffff", 1.6, .4)
    return y, y + height


def pad_md(a, x, y, c="#23262c"):
    a.path(f"M{x} {y + 12}Q{x + 2} {y} {x + 18} {y + 3}Q{x + 33} {y + 7} {x + 48} {y + 3}Q{x + 64} {y} {x + 66} {y + 12}Q{x + 69} {y + 32} {x + 55} {y + 33}Q{x + 47} {y + 32} {x + 42} {y + 26}H{x + 24}Q{x + 19} {y + 32} {x + 11} {y + 33}Q{x - 3} {y + 32} {x} {y + 12}Z", c, "#0b0c0e")
    a.dot(x + 15, y + 15, 8, "#3a3f49"); a.cross(x + 15, y + 15, 6, "#15171b")


def pad_flat(a, x, y, w, h, c, face, buttons, r=5):
    """A plain rectangular pad"""
    a.box(x, y, w, h, r, c)
    a.rect(x + 4, y + h * .24, w - 8, h * .58, face, 2)
    a.cross(x + 15, y + h * .53, 7)
    for i, b in enumerate(buttons):
        a.dot(x + w - 10 - 13 * (len(buttons) - 1 - i), y + h * .58, 4.8, b)


def pad_sony(a, x, y, c="#b9bdc4"):
    a.path(f"M{x + 13} {y}H{x + 65}Q{x + 76} {y + 2} {x + 78} {y + 20}L{x + 80} {y + 42}Q{x + 78} {y + 52} {x + 69} {y + 47}L{x + 58} {y + 30}H{x + 20}L{x + 9} {y + 47}Q{x} {y + 52} {x - 2} {y + 42}L{x} {y + 20}Q{x + 2} {y + 2} {x + 13} {y}Z", c)
    a.cross(x + 16, y + 15, 8)
    for dx, dy, col in ((0, -7, "#36a889"), (7, 0, "#d8505a"), (0, 7, "#5a86d8"), (-7, 0, "#d57ab0")):
        a.dot(x + 62 + dx, y + 15 + dy, 3.6, col)


def handheld(a, x, y, w, h, c, bezel, scr, round_corner=False):
    a.shadow(x + w / 2, y + h + 2, w / 2 + 4, 8)
    q = 26 if round_corner else 9
    a.path(f"M{x + 9} {y}H{x + w - 9}Q{x + w} {y} {x + w} {y + 9}V{y + h - q}Q{x + w} {y + h} {x + w - q} {y + h}H{x + 9}Q{x} {y + h} {x} {y + h - 9}V{y + 9}Q{x} {y} {x + 9} {y}Z", c)
    a.stroke(f"M{x + 5} {y + 12}V{y + h - 14}", "#fff", 2, .45)
    a.box(x + 11, y + 14, w - 22, h * .4, 5, bezel, sw=1.8)
    a.screen(x + 23, y + 20, w - 46, h * .4 - 12, scr)


def arcade(a, body, side, marquee, scr="#4f97e6", shots=("#ffd83c", "#52d64a", "#4da3ff")):
    a.shadow(98, 178, 62, 9)
    a.path("M136 12L154 20V172L136 178Z", mix(side, -.25))
    a.path("M38 12H136V48L128 56V98L146 118V178H30V118L46 98V56L38 48Z", body)
    a.stroke("M41 15V47L49 55V98L33 119V174", side, 5)
    a.box(44, 17, 87, 27, 3, marquee, sw=2)
    a.gloss("M46 19H129V27Q88 34 46 27Z", .4)
    a.box(52, 54, 72, 47, 4, "#1c1f25"); a.screen(58, 59, 60, 37, scr)
    a.path("M46 103H129L144 122H32Z", "#30353f")
    a.stroke("M62 114V104", "#d6dae2", 4); a.dot(62, 101, 6.5, "#f0483a")
    for i, s in enumerate(shots):
        a.dot(90 + i * 15, 112, 4.6, s)
    a.box(68, 134, 40, 32, 3, "#22252c"); a.box(74, 140, 11, 17, 1, "#8b93a2", sw=1.4); a.box(91, 140, 11, 17, 1, "#8b93a2", sw=1.4)
    a.rect(78, 143, 3, 9, "#ff9a3c"); a.rect(95, 143, 3, 9, "#ff9a3c")


def keyboard(a, x, y, w, rows, c, gap=1.6, h=8):
    for r, n in enumerate(rows):
        k = (w - gap * (n - 1)) / n
        for i in range(n):
            a.raw(f'<rect x="{x + i * (k + gap):.1f}" y="{y + r * (h + gap):.1f}" width="{k:.1f}" height="{h}" rx="1.3" fill="{c}" stroke="{mix(c, -.45)}" stroke-width=".7"/>')


# ------------------------------------------------------------------ the systems

def megadrive(a, extra=None):
    y, b = slab(a, 40, "#2a2d34", height=24)
    a.oval(94, 74, 57, 32, "#1b1d22", "#08090b"); a.oval(94, 74, 46, 25, "#32363f", "#08090b")
    a.stroke("M43 66A54 28 0 0 1 146 68", "#e8ebf2", 2, .8)
    a.box(56, 68, 76, 11, 3, "#0c0d10", "#000")
    a.rect(24, 94, 26, 7, "#101115", 2); a.rect(27, 95.5, 9, 4, "#d23a3a", 1)
    a.box(153, 88, 15, 9, 2, "#c4c8d0", sw=1.4); a.vents(147, 52, 14, 4, 6, "#0c0d10")
    a.rect(22, y + 6, 34, 11, "#0c0d10", 3); a.rect(62, y + 6, 34, 11, "#0c0d10", 3); a.dot(166, y + 12, 3, "#ff4a3c")
    if extra: extra(a)
    a.cable("M78 126Q78 148 96 146")
    pad_md(a, 92, 136)
    for i in range(3): a.dot(132 + i * 10, 158 - i * 4, 4.2, "#8d939f")


def sega32x(a):
    def top(a):
        a.path("M52 28Q94 12 138 28L146 66Q94 88 44 66Z", "#17191d", "#000")
        a.oval(95, 36, 34, 9, "#33373f", "#000"); a.box(68, 32, 54, 7, 2, "#08090b", "#000")
        a.stroke("M52 58Q95 76 138 58", "#d23a3a", 2.6)
    megadrive(a, top)


def segacd(a):
    a.shadow(96, 150, 86, 11)
    a.path("M20 96H172L180 128V146H12V128Z", "#1e2025", "#050506")
    a.box(22, 130, 104, 11, 2, "#0b0c0f", "#000"); a.stroke("M28 135.500H120", "#6b7280", 1.6)
    a.dot(160, 136, 3, "#52d64a"); a.dot(150, 136, 3, "#ff4a3c")
    a.path("M34 44H158L170 98H22Z", "#2a2d34", "#08090b"); a.path("M22 98H170V112H22Z", "#1d1f24", "#050506")
    a.oval(92, 72, 50, 25, "#1b1d22", "#08090b"); a.oval(92, 72, 40, 19, "#32363f", "#08090b"); a.box(60, 67, 64, 9, 3, "#0c0d10", "#000")
    a.raw('<circle cx="146" cy="146" r="33" fill="#dfe5ee" stroke="#737c8c" stroke-width="2.4"/><path d="M146 146L118 128A33 33 0 0 1 138 114Z" fill="#a8e6ff"/>'
          '<path d="M146 146L174 164A33 33 0 0 1 154 178Z" fill="#ffd0ec"/><circle cx="146" cy="146" r="9" fill="#fff" stroke="#8c95a6" stroke-width="2"/><circle cx="146" cy="146" r="3.500" fill="#444"/>')


def mastersystem(a):
    y, b = slab(a, 46, "#23262c", height=24)
    a.path("M96 46H164L178 116H96Z", "#a3202c", "#2b0508"); a.box(50, 60, 86, 30, 3, "#15171b", "#000"); a.box(60, 70, 66, 9, 2, "#050607", "#000")
    a.box(34, 98, 26, 8, 2, "#4b515d", sw=1.4); a.box(64, 98, 14, 8, 2, "#4b515d", sw=1.4)
    a.rect(20, y + 6, 32, 11, "#0b0c0f", 2); a.rect(58, y + 6, 32, 11, "#0b0c0f", 2); a.dot(166, y + 12, 3, "#ff4a3c")
    a.cable("M74 134Q74 152 96 150"); a.box(94, 140, 74, 34, 4, "#1b1d22", "#000"); a.box(100, 147, 21, 21, 3, "#3a3f49", "#000", 1.6)
    a.dot(110.5, 157.5, 4, "#c4c8d0"); a.dot(138, 158, 6.5, "#4b515d"); a.dot(155, 158, 6.5, "#4b515d")


def sg1000(a):
    y, b = slab(a, 50, "#e9e6da", height=22)
    a.box(44, 62, 104, 30, 3, "#2b2f38", "#000"); a.box(64, 72, 64, 9, 2, "#0b0c0f", "#000")
    a.box(26, 100, 20, 9, 2, "#c0392f", sw=1.4); a.vents(152, 72, 12, 4, 6, "#a7a28e")
    a.stroke(f"M22 {y + 11}H170", "#2c5fb0", 5)
    a.cable("M70 140Q70 156 100 154"); a.box(98, 142, 66, 30, 4, "#2b2f38", "#000"); a.stroke("M114 156V145", "#9aa1ae", 6); a.dot(114, 144, 6, "#15171b")
    a.dot(137, 158, 6, "#c0392f"); a.dot(153, 158, 6, "#c0392f")


def saturn(a):
    y, b = slab(a, 42, "#50555f", height=26)
    a.oval(96, 74, 55, 29, "#3c4048", "#121418"); a.oval(96, 74, 48, 24, "#5c626d", "#121418"); a.stroke("M60 62A46 22 0 0 1 128 60", "#fff", 2, .35)
    a.oval(96, 74, 9, 5, "#b9bec8")
    a.oval(38, 100, 11, 5, "#8b91b8"); a.oval(154, 100, 11, 5, "#8b91b8"); a.oval(66, 106, 6, 3, "#8b91b8")
    a.rect(26, y + 7, 40, 12, "#15171b", 3); a.rect(74, y + 7, 40, 12, "#15171b", 3); a.dot(162, y + 13, 3, "#52d64a")
    a.cable("M94 137Q94 148 106 146"); pad_md(a, 102, 140, "#3c4048")
    for i in range(3): a.dot(142 + i * 10, 163 - i * 4, 4.2, "#9aa1ae"); a.dot(140 + i * 9, 154 - i * 4, 3, "#777e8b")


def dreamcast(a):
    y, b = slab(a, 40, "#e8eaee", height=28)
    a.oval(96, 71, 57, 31, "#d2d6dd", "#8a909c"); a.oval(96, 71, 48, 25, "#f3f5f8", "#9aa1ad")
    a.path("M89 98L103 98L96 90Z", "#f0862e", sw=1.4)
    a.oval(37, 102, 10, 4.6, "#c2c7d0"); a.oval(155, 102, 10, 4.6, "#c2c7d0")
    for i in range(4): a.rect(24 + i * 37, y + 8, 28, 12, "#3a3f49", 4)
    a.cable("M112 138Q112 146 118 146", "#c9cdd6")
    a.path("M96 158Q98 138 116 139H158Q176 138 178 158Q180 180 168 180Q160 178 157 169H117Q114 178 106 180Q94 180 96 158Z", "#eef0f4", "#8a909c")
    a.box(123, 143, 28, 20, 3, "#5b616d"); a.screen(127, 146, 20, 13, "#8fc7a0")
    a.dot(109, 151, 6, "#b6bcc7"); a.cross(108, 165, 5)
    for dx, dy, c in ((0, -6, "#e8c23a"), (6, 0, "#4a86d8"), (0, 6, "#d8453c"), (-6, 0, "#3fa85a")): a.dot(166 + dx, 154 + dy, 3.1, c)


def psx(a):
    y, b = slab(a, 38, "#c3c6cc", height=26)
    a.oval(96, 69, 51, 29, "#b2b6bd", "#6d727c"); a.oval(96, 69, 44, 24, "#cdd0d6", "#7c828d"); a.stroke("M62 58A42 21 0 0 1 126 55", "#fff", 2.2, .7)
    a.oval(38, 97, 11, 5.5, "#a4a8b0"); a.oval(153, 97, 13, 6.500, "#a4a8b0"); a.dot(62, 103, 2, "#52d64a")
    a.slits(24, 54, 14, 1, 5, "#8a8f99"); a.vents(148, 52, 12, 4, 5, "#8a8f99")
    for x in (28, 98): a.rect(x, y + 4, 62, 6, "#8f949e", 2); a.rect(x + 6, y + 13, 50, 9, "#3a3f49", 3)
    a.cable("M118 133Q118 142 126 140", "#a4a8b0"); pad_sony(a, 90, 136)


def psp(a):
    a.shadow(96, 144, 82, 10)
    a.path("M42 50H150Q184 54 184 94T150 138H42Q8 134 8 94T42 50Z", "#23262c", "#050607")
    a.stroke("M42 54H150Q178 58 180 88", "#fff", 2, .35)
    a.screen(42, 59, 108, 66, "#3f8fe0", 3)
    a.gloss("M44 100Q80 80 148 92V123H44Z", .16)
    a.cross(25, 88, 10, "#4b515d"); a.dot(25, 113, 5.5, "#4b515d")
    for dx, dy, c in ((0, -10, "#49b596"), (10, 0, "#d8606a"), (0, 10, "#6a94dc"), (-10, 0, "#d58ab8")): a.dot(167 + dx * .95, 90 + dy, 4.8, c)
    for i in range(6): a.rect(57 + i * 14, 129, 9, 3.6, "#8b91a0", 1.6)


def nes(a):
    a.shadow(96, 132, 86, 11)
    a.path("M26 44H166L180 82H12Z", "#d9d8d2", "#6f6e68"); a.path("M118 44H132L140 82H120Z", "#3a3c42", "#1c1d21", 1.4)
    a.path("M12 82H180V104H12Z", "#c9c8c2", "#6f6e68"); a.path("M12 104H180L174 128H18Z", "#8c8d92", "#44454a")
    a.box(20, 86, 98, 15, 2, "#b4b3ad", "#6f6e68", 1.6); a.stroke("M24 97.500H114", "#6f6e68", 2)
    a.box(24, 109, 15, 9, 2, "#4b4d54", sw=1.4); a.box(43, 109, 15, 9, 2, "#4b4d54", sw=1.4); a.dot(68, 113.5, 2.6, "#ff3c30")
    a.rect(118, 107, 20, 15, "#2a2c31", 2); a.rect(144, 107, 20, 15, "#2a2c31", 2)
    a.cable("M128 122Q128 144 112 146"); pad_flat(a, 66, 140, 84, 36, "#d3d2cc", "#26282d", ("#d2322e", "#d2322e"))


def fds(a):
    a.shadow(96, 160, 78, 10)
    a.box(24, 96, 146, 62, 6, "#a82432", "#3c070d"); a.box(36, 112, 104, 17, 3, "#1b1d22", "#000"); a.stroke("M42 120.500H134", "#5b616d", 2)
    a.box(150, 110, 11, 22, 2, "#e8d9a8", sw=1.4); a.dot(155, 145, 3, "#ff4a3c")
    a.path("M38 42H156L166 84H28Z", "#efe9d8", "#8a8168"); a.path("M28 84H166V96H28Z", "#d9d1ba", "#8a8168")
    a.box(62, 50, 70, 24, 3, "#a82432", "#3c070d"); a.box(72, 57, 50, 8, 2, "#300810", "#000")
    a.box(74, 134, 48, 44, 3, "#e8c02e", "#6b5200"); a.box(80, 139, 36, 18, 1, "#fff8dc", "#a08a3a", 1.2); a.dot(98, 168, 5, "#8a6d10")


def snes(a):
    """The European, Australian and Japanese one: rounder, with grey switches and four coloured buttons"""
    a.shadow(96, 140, 84, 11)
    a.path("M40 42H152Q162 42 165 52L178 108H14L27 52Q30 42 40 42Z", "#d6d7dc", "#6f717c")
    a.path("M14 108H178V126Q176 138 162 138H30Q16 138 14 126Z", "#bfc1ca", "#6f717c"); a.stroke("M18 110.500H174", "#fff", 1.6, .5)
    a.path("M56 42H136L144 108H48Z", "#c4c5cd", "#7c7e89", 1.8); a.box(56, 58, 80, 18, 6, "#6d6f7a", "#33353d"); a.box(64, 64, 64, 7, 2, "#24262c", "#000", 1.4)
    a.box(56, 88, 19, 13, 4, "#7d7f8b", sw=1.6); a.box(87, 90, 18, 9, 4, "#a3a5b0", sw=1.4); a.box(117, 88, 19, 13, 4, "#7d7f8b", sw=1.6)
    a.rect(26, 116, 38, 13, "#4a4c57", 6); a.rect(72, 116, 38, 13, "#4a4c57", 6); a.dot(160, 122, 3, "#ff4a3c")
    a.cable("M92 136Q92 148 100 148")
    a.path("M92 158Q92 142 108 142H164Q182 142 182 158T164 175Q156 175 152 171H122Q118 175 110 175Q92 175 92 158Z", "#dcdde2", "#6f717c")
    a.cross(109, 158, 7.5); a.dot(165, 158, 12, "#8b8d99")
    for dx, dy, c in ((0, -6, "#3f7fd8"), (6, 0, "#d8453c"), (0, 6, "#ecc63a"), (-6, 0, "#3fa85a")): a.dot(165 + dx, 158 + dy, 3.4, c)


def satellaview(a):
    a.shadow(96, 156, 84, 11)
    a.box(16, 112, 162, 40, 6, "#c6c8cf", "#6f717c"); a.box(28, 122, 58, 10, 3, "#8b8d99", sw=1.4); a.dot(154, 132, 3.4, "#52d64a"); a.dot(142, 132, 3.4, "#ff9a3c")
    a.path("M34 58H160L170 100H24Z", "#dcdde2", "#74757f"); a.path("M24 100H170V114H24Z", "#c2c3cc", "#74757f")
    a.box(60, 66, 74, 14, 4, "#8b8d99", "#3f414b"); a.box(68, 70, 58, 6, 2, "#2a2c33", "#000", 1.4)
    a.box(56, 86, 15, 9, 3, "#4a86d8", sw=1.4); a.box(122, 86, 15, 9, 3, "#4a86d8", sw=1.4)
    a.path("M118 14Q112 54 152 58Q166 58 172 50Z", "#e6eaf2", "#6f7684"); a.stroke("M146 34L164 20", "#6f7684", 3.5); a.dot(165, 19, 5, "#e0482a")


def n64(a):
    a.shadow(96, 140, 86, 11)
    a.path("M34 50Q96 36 158 50L178 102Q160 112 142 106Q96 96 50 106Q32 112 14 102Z", "#3b3f48", "#0e1014")
    a.path("M14 102Q32 112 50 106Q96 96 142 106Q160 112 178 102V122Q170 138 152 136L140 124Q96 112 52 124L40 136Q22 138 14 122Z", "#2b2e35", "#0e1014")
    a.box(58, 54, 76, 13, 4, "#14161a", "#000"); a.stroke("M62 57H130", "#5b616d", 1.6)
    a.box(38, 84, 19, 10, 3, "#23262c", "#000", 1.4); a.box(136, 84, 19, 10, 3, "#23262c", "#000", 1.4); a.dot(96, 82, 3, "#ff4a3c")
    for i in range(4): a.oval(74 + i * 15, 110 + abs(i - 1.5) * 1.2, 5.6, 4.6, "#8d939f", "#0e1014", 1.4)
    a.cable("M96 116Q96 126 100 128")
    a.path("M76 140Q80 126 98 130Q106 126 122 126T146 130Q164 126 168 140Q176 170 166 176Q156 176 150 156H134L128 178Q122 186 116 178L110 156H94Q88 176 78 176Q68 170 76 140Z", "#a9adb6", "#4b505b")
    a.cross(90, 142, 7); a.dot(122, 158, 7, "#6b717d"); a.dot(122, 158, 3.6, "#c9cdd6"); a.dot(122, 137, 3.6, "#d8453c")
    a.dot(143, 150, 4.4, "#3f7fd8"); a.dot(135, 143, 4, "#3fa85a")
    for dx, dy in ((0, -6), (6, 0), (0, 6), (-6, 0)): a.dot(157 + dx, 141 + dy, 3, "#ecc63a")


def n64dd(a):
    a.shadow(96, 164, 86, 11)
    a.path("M18 112H174L180 142V158H12V142Z", "#30343c", "#0e1014"); a.box(56, 143, 80, 9, 2, "#0b0c0f", "#000"); a.dot(158, 148, 3, "#ff9a3c")
    a.path("M34 40Q96 26 158 40L176 92Q160 102 142 96Q96 86 50 96Q32 102 16 92Z", "#3b3f48", "#0e1014")
    a.path("M16 92Q32 102 50 96Q96 86 142 96Q160 102 176 92V112Q168 124 152 122L140 112Q96 100 52 112L40 122Q24 124 16 112Z", "#2b2e35", "#0e1014")
    a.box(58, 44, 76, 13, 4, "#14161a", "#000"); a.box(38, 74, 19, 10, 3, "#23262c", "#000", 1.4); a.box(136, 74, 19, 10, 3, "#23262c", "#000", 1.4)
    for i in range(4): a.oval(74 + i * 15, 100 + abs(i - 1.5) * 1.2, 5.6, 4.6, "#8d939f", "#0e1014", 1.4)
    a.box(70, 126, 52, 50, 4, "#5b616d", "#1b1d22"); a.box(76, 131, 40, 20, 1, "#d3e4f4", "#6b7484", 1.2); a.box(86, 158, 20, 18, 1, "#c4c8d0", sw=1.4)


def gb(a, c="#cfcfc8", bez="#6b6d7c", scr="#9bb04a", ab="#a0265e", pal=None):
    handheld(a, 46, 8, 100, 170, c, bez, scr, True)
    a.dot(63, 46, 2, "#ff3c30"); a.stroke("M66 27H126", "#8a3a68", 1.2, .0)
    a.cross(70, 116, 13); a.dot(127, 108, 8, ab); a.dot(107, 118, 8, ab)
    a.stroke("M78 147L88 143M96 147L106 143", "#7d7f8c", 5)
    for i in range(4): a.stroke(f"M{114 + i * 7} {164 - i * 1.5}L{119 + i * 7} {152 - i * 1.5}", "#8b8c86" if c == "#cfcfc8" else mix(c, -.4), 3)


def gbc(a):
    gb(a, "#7a4fc0", "#23262c", "#6fc4e8", "#2b2f38")


def sgb(a):
    a.shadow(96, 164, 62, 9)
    a.box(36, 58, 120, 104, 9, "#d3d4da", "#74757f"); a.box(48, 96, 96, 48, 4, "#8b8d99", "#3f414b"); a.screen(56, 102, 80, 36, "#9bb04a")
    for i in range(7): a.stroke(f"M{54 + i * 14} 162V152", "#8b8d99", 4)
    a.box(56, 16, 80, 66, 6, "#a9abb0", "#54565e"); a.box(66, 28, 60, 38, 3, "#e9e6da", "#74757f", 1.6); a.rect(70, 32, 52, 12, "#7a5fc0", 1); a.cross(82, 55, 7, "#7a5fc0"); a.dot(108, 55, 4.5, "#a0265e")
    a.rect(50, 80, 92, 5, "#4a4c57", 2)


def gba(a):
    a.shadow(96, 142, 80, 10)
    a.path("M40 46Q96 36 152 46Q184 50 186 88Q186 128 154 136Q96 144 38 136Q6 128 6 88Q8 50 40 46Z", "#5b4bb8", "#1d1548")
    a.stroke("M42 50Q96 41 150 50Q178 54 181 82", "#fff", 2, .5)
    a.path("M52 54H140Q146 90 140 126H52Q46 90 52 54Z", "#23262c", "#050607"); a.screen(58, 62, 76, 52, "#5fb0ea")
    a.cross(27, 84, 11); a.dot(172, 77, 7.5, "#c9cdd6"); a.dot(156, 90, 7.5, "#c9cdd6")
    a.oval(31, 111, 4.6, 3, "#c9cdd6", sw=1.2); a.oval(36, 120, 4.6, 3, "#c9cdd6", sw=1.2)
    for i in range(3): a.stroke(f"M150 {112 + i * 6}L168 {108 + i * 6}", "#1d1548", 2.4)


def nds(a):
    a.shadow(96, 178, 66, 8)
    a.box(32, 10, 128, 78, 8, "#c2c7d0", "#5b616d"); a.box(54, 20, 84, 58, 3, "#23262c", "#000"); a.screen(60, 25, 72, 48, "#5fb0ea")
    for sx in (43, 149):
        for i in range(3): a.dot(sx, 40 + i * 9, 1.8, "#5b616d")
    a.box(36, 86, 120, 9, 3, "#8b91a0", "#444a55"); a.box(32, 93, 128, 82, 8, "#d3d7de", "#5b616d")
    a.box(56, 103, 80, 60, 3, "#23262c", "#000"); a.screen(62, 108, 68, 50, "#8fd08a")
    a.cross(44, 126, 9.5)
    for dx, dy in ((0, -8), (8, 0), (0, 8), (-8, 0)): a.dot(148 + dx * .9, 126 + dy, 3.6, "#f3f5f8")
    a.stroke("M112 142L172 166", "#2b2f38", 6); a.stroke("M112 142L106 139", "#e8ebf2", 4)


def virtualboy(a):
    a.shadow(96, 176, 56, 8)
    a.stroke("M92 116L56 172M100 116L136 172M56 172H136", "#15171b", 7)
    a.path("M26 44Q30 26 54 26H138Q162 26 166 44L176 84Q178 116 152 120H124Q112 120 108 106H84Q80 120 68 120H40Q14 116 16 84Z", "#b8242c", "#3c0509")
    a.gloss("M34 42Q40 32 54 32H138Q152 32 158 42Q96 54 34 42Z", .35)
    a.path("M30 66Q32 56 44 56H148Q160 56 162 66L166 86Q166 106 150 108H128Q118 108 114 94H78Q74 108 64 108H42Q26 106 26 86Z", "#1b1d22", "#000")
    a.oval(54, 82, 17, 14, "#6e0f16", "#000"); a.oval(138, 82, 17, 14, "#6e0f16", "#000"); a.stroke("M44 78H64M128 78H148M46 84H60M132 84H146", "#ff4a4a", 2.4)


def pokemini(a):
    a.shadow(96, 170, 48, 8)
    a.path("M58 28Q96 16 134 28Q148 34 148 60V130Q146 166 96 168Q46 166 44 130V60Q44 34 58 28Z", "#4a86d8", "#14305e")
    a.box(56, 44, 80, 58, 8, "#23262c", "#000"); a.screen(64, 51, 64, 44, "#a9bf8a"); a.cross(72, 128, 12); a.dot(122, 122, 8, "#ecc63a"); a.oval(100, 146, 8, 5, "#ecc63a")


def gameandwatch(a):
    a.shadow(96, 146, 84, 9)
    a.box(10, 42, 172, 100, 9, "#b8242c", "#4a070b"); a.box(16, 48, 160, 88, 6, "#d9c48a", "#6b5a2a", 1.8)
    a.box(52, 56, 88, 62, 4, "#23262c", "#000"); a.screen(58, 62, 76, 50, "#c3cdb0")
    a.raw('<g fill="#23262c"><circle cx="96" cy="76" r="5"/><path d="M92 82H100L103 96H98L104 106H99L95 98L90 106H85L91 95L88 88L82 92L80 88Z"/><circle cx="74" cy="72" r="4"/><circle cx="116" cy="90" r="4"/></g>')
    a.dot(34, 106, 11, "#c0392f"); a.dot(158, 106, 11, "#c0392f")
    for i in range(3): a.box(150, 58 + i * 11, 16, 6, 2, "#8b91a0", sw=1.2)


def gamegear(a):
    a.shadow(96, 146, 84, 10)
    a.path("M34 40H158Q184 42 184 74V108Q182 140 156 142H36Q10 140 8 108V74Q8 42 34 40Z", "#2a2d34", "#050607")
    a.stroke("M34 44H158Q178 46 180 70", "#fff", 2, .35)
    a.box(48, 50, 96, 78, 8, "#101216", "#000"); a.screen(58, 58, 76, 58, "#59c0d8"); a.stroke("M54 122H138", "#d8453c", 2)
    a.dot(28, 88, 14, "#15171b"); a.cross(28, 88, 9.5, "#4b515d"); a.dot(156, 100, 8, "#4b515d"); a.dot(172, 88, 8, "#4b515d"); a.box(155, 62, 17, 8, 3, "#4a86d8", sw=1.4)


def lynx(a):
    a.shadow(96, 140, 86, 10)
    a.path("M20 52H172Q186 54 186 70V116Q184 134 170 136H22Q8 134 6 116V70Q8 54 20 52Z", "#4a4f5a", "#14161b")
    a.path("M52 52H140L146 136H46Z", "#30343c", "#14161b", 1.6); a.screen(58, 62, 76, 58, "#e8a23c"); a.gloss("M58 104L84 84L104 100L134 78V120H58Z", .22)
    a.dot(27, 92, 14, "#23262c"); a.cross(27, 92, 10, "#8b91a0")
    for x, y in ((160, 74), (174, 80), (160, 112), (174, 106)): a.dot(x, y, 5.6, "#c0392f")
    a.stroke("M50 128H142", "#e07a28", 3)


def ngp(a, c="#3a4a8a", scr="#b9c4a8"):
    a.shadow(96, 146, 80, 9)
    a.path("M24 46H168Q182 48 182 62V128Q180 140 166 142H26Q12 140 10 128V62Q12 48 24 46Z", c, mix(c, -.7))
    a.stroke("M24 50H168", "#fff", 2, .45)
    a.box(50, 54, 90, 78, 7, "#23262c", "#000"); a.screen(58, 61, 74, 62, scr)
    a.dot(30, 84, 14, "#15171b"); a.dot(30, 84, 8, "#5b616d"); a.dot(155, 92, 7.5, "#d8453c"); a.dot(169, 78, 7.5, "#ecc63a"); a.oval(162, 118, 8, 4, "#c9cdd6", sw=1.4)


def ngpc(a):
    ngp(a, "#8a93a6", "#5fb0ea")


def wonderswan(a, c="#d6d8dc", scr="#b3bfa0"):
    a.shadow(96, 146, 84, 9)
    a.path("M18 50H174Q184 50 184 62V130Q184 142 174 142H18Q8 142 8 130V62Q8 50 18 50Z", c, mix(c, -.65)); a.stroke("M18 54H174", "#fff", 2, .5)
    a.box(56, 58, 92, 74, 5, "#30343c", "#000"); a.screen(63, 64, 78, 60, scr)
    for cy in (76, 112):
        for dx, dy in ((0, -9), (9, 0), (0, 9), (-9, 0)): a.dot(32 + dx, cy + dy, 4.4, "#4b515d")
    a.dot(159, 116, 6.5, "#4b515d"); a.dot(173, 106, 6.5, "#4b515d")


def wonderswancolor(a):
    wonderswan(a, "#3f6fb8", "#ee9d5a")


def pcengine(a):
    a.shadow(96, 126, 66, 9)
    a.path("M46 38H146L158 98H34Z", "#efeee8", "#85837a"); a.path("M34 98H158V118Q158 124 152 124H40Q34 124 34 118Z", "#d6d4ca", "#85837a")
    a.box(58, 74, 76, 12, 3, "#c2c0b4", "#85837a", 1.6); a.rect(64, 78, 64, 4, "#23262c", 2); a.box(46, 50, 22, 9, 2, "#d8542a", sw=1.4); a.stroke("M76 54H136", "#d8542a", 2.4)
    a.dot(52, 111, 6, "#3a3f49"); a.stroke("M124 111H148", "#85837a", 3)
    a.cable("M52 116Q52 146 72 148", "#c2c0b4"); pad_flat(a, 68, 136, 88, 38, "#efeee8", "#3a3f49", ("#8b91a0", "#8b91a0"))


def pcecd(a):
    a.shadow(96, 156, 86, 11)
    a.path("M20 66H172L182 126H10Z", "#dedcd2", "#7c7a70"); a.path("M10 126H182V146Q182 152 176 152H16Q10 152 10 146Z", "#c6c4b8", "#7c7a70")
    a.path("M100 70H164L172 120H98Z", "#efeee8", "#85837a", 1.6); a.oval(134, 95, 28, 20, "#c9d3e2", "#737c8c"); a.oval(134, 95, 6, 4.5, "#ffffff", "#737c8c", 1.4); a.stroke("M112 88A26 17 0 0 1 130 78", "#fff", 3, .9)
    a.path("M30 70H88L86 116H20Z", "#f6f5f0", "#85837a", 1.8); a.box(34, 92, 44, 9, 2, "#23262c", "#000", 1.2); a.box(36, 78, 15, 7, 2, "#d8542a", sw=1.2)
    a.dot(30, 139, 6, "#3a3f49"); a.dot(166, 139, 3, "#ff4a3c"); a.rect(54, 134, 70, 9, "#8b8a80", 3)


def neogeo(a):
    y, b = slab(a, 30, "#23262c", height=20)
    a.path("M54 36H138L142 84H50Z", "#15171b", "#000"); a.box(62, 50, 68, 12, 2, "#050607", "#000"); a.stroke("M28 92H164", "#d9a514", 3)
    a.rect(24, y + 6, 26, 9, "#050607", 2); a.rect(142, y + 6, 26, 9, "#050607", 2); a.dot(96, y + 10, 3, "#ff4a3c")
    a.cable("M40 114Q40 126 56 128"); a.path("M36 130H164L178 176H22Z", "#2d3139", "#000"); a.stroke("M42 134H158", "#fff", 1.6, .4)
    a.stroke("M62 156V138", "#c4c8d0", 6); a.dot(62, 134, 9.5, "#15171b")
    for i, c in enumerate(("#d8453c", "#ecc63a", "#3fa85a", "#4a86d8")): a.dot(102 + i * 17, 156 - (3 if i in (1, 2) else 0), 6.8, c)


def neogeocd(a):
    y, b = slab(a, 46, "#23262c", height=26)
    a.oval(96, 78, 58, 28, "#15171b", "#000"); a.oval(96, 78, 47, 22, "#3a3f49", "#000"); a.stroke("M60 70A46 19 0 0 1 122 61", "#fff", 2, .5); a.oval(96, 78, 8, 4.5, "#d9a514", "#000", 1.4)
    a.box(26, 102, 18, 8, 2, "#8b91a0", sw=1.4); a.box(148, 102, 18, 8, 2, "#8b91a0", sw=1.4); a.rect(26, y + 7, 30, 11, "#050607", 2); a.rect(64, y + 7, 30, 11, "#050607", 2); a.stroke(f"M106 {y + 13}H166", "#d9a514", 3)
    a.cable("M80 142Q80 152 96 152"); a.path("M94 154Q96 144 110 144H162Q176 144 178 156Q180 178 164 178H108Q92 178 94 154Z", "#2d3139", "#000"); a.dot(112, 161, 8.5, "#4b515d"); a.dot(112, 161, 4, "#15171b")
    for i, c in enumerate(("#d8453c", "#ecc63a", "#3fa85a", "#4a86d8")): a.dot(134 + i * 11, 164 - i * 3, 4.3, c)


def atari2600(a):
    a.shadow(96, 138, 86, 11)
    a.path("M30 42H162L174 70H18Z", "#1d1f24", "#000"); a.box(58, 48, 76, 14, 2, "#050607", "#000")
    a.path("M18 70H174L180 104H12Z", "#2a2d34", "#000"); a.vents(24, 76, 144, 5, 5.4, "#08090b", 2.6)
    a.path("M12 104H180V126Q180 132 174 132H18Q12 132 12 126Z", "#8a5226", "#3a1f0a")
    for i, yy in enumerate((110, 116, 122, 127)): a.stroke(f"M16 {yy}Q60 {yy - 3 + i} 100 {yy}T176 {yy}", "#5e3412", 1.5, .8)
    for x in (30, 44, 142, 156): a.stroke(f"M{x} 67V58", "#d6dae2", 4)
    a.cable("M140 132Q140 148 134 150"); a.box(98, 148, 60, 30, 5, "#1b1d22", "#000"); a.stroke("M128 158V128", "#0b0c0f", 8); a.stroke("M126 150V130", "#5b616d", 1.6); a.dot(107, 156, 4.6, "#e0482a"); a.oval(128, 160, 13, 6, "#30343c", "#000")


def c64(a):
    a.shadow(96, 148, 88, 10)
    a.path("M26 66H166L184 122V140H8V122Z", "#b9a88c", "#5a4c38"); a.path("M8 122H184V138Q184 144 178 144H14Q8 144 8 138Z", "#9c8b6f", "#5a4c38")
    a.stroke("M27 69H165", "#fff", 1.6, .5); a.rect(30, 73, 16, 5, "#d8453c", 1); a.vents(118, 74, 42, 2, 4.5, "#7d6d53")
    keyboard(a, 28, 84, 116, (16, 15, 15, 14), "#4a3b2c", h=8.4); a.raw(f'<rect x="52" y="{84 + 40}" width="66" height="7.500" rx="2" fill="#4a3b2c" stroke="#221a12"/>')
    for i in range(4): a.box(152, 84 + i * 10, 14, 8, 1.5, "#c9b692", sw=1)


def amiga(a, c="#dcd6c4", trim="#8f8a7a"):
    a.shadow(96, 150, 90, 10)
    a.path("M24 52H168L186 126V142H6V126Z", c, "#7a7462"); a.path("M6 126H186V140Q186 146 180 146H12Q6 146 6 140Z", mix(c, -.12), "#7a7462")
    a.vents(34, 60, 124, 4, 4.4, trim, 1.8); keyboard(a, 24, 84, 116, (15, 14, 14, 13), "#f4f1e6", h=7.6); a.raw('<rect x="48" y="121" width="70" height="6" rx="2" fill="#f4f1e6" stroke="#8f8a7a"/>')
    keyboard(a, 148, 84, 24, (4, 4, 4, 4), "#cfc9b6", h=7.6); a.rect(146, 74, 10, 4, "#ff4a3c", 1); a.rect(159, 74, 10, 4, "#52d64a", 1)


def amiga500(a):
    amiga(a)
    a.path("M150 152H172Q178 152 178 160V172Q178 180 161 180T144 172V160Q144 152 150 152Z", "#dcd6c4", "#7a7462"); a.box(148, 155, 11, 9, 2, "#f4f1e6", sw=1.2); a.box(163, 155, 11, 9, 2, "#f4f1e6", sw=1.2)


def amiga1200(a):
    amiga(a, "#e6e3da", "#9a978c")
    a.raw('<g transform="rotate(-8 60 164)"><rect x="40" y="146" width="36" height="36" rx="2" fill="#3a4a8a" stroke="#141c40" stroke-width="2"/><rect x="49" y="147" width="18" height="12" fill="#c4c8d0"/><rect x="60" y="149" width="4" height="8" fill="#3a3f49"/><rect x="45" y="164" width="26" height="17" fill="#f4f1e6"/></g>')


def amigacd32(a):
    y, b = slab(a, 40, "#4a4d58", height=24)
    a.oval(96, 72, 55, 30, "#383b44", "#101116"); a.oval(96, 72, 46, 24, "#5a5e6b", "#101116"); a.stroke("M62 61A44 21 0 0 1 126 58", "#fff", 2, .45)
    a.box(28, 98, 30, 8, 3, "#8b91a0", sw=1.4); a.dot(154, 101, 3, "#52d64a"); a.dot(165, 101, 3, "#ff9a3c"); a.rect(26, y + 6, 26, 11, "#15171b", 2); a.rect(60, y + 6, 26, 11, "#15171b", 2)
    a.cable("M74 134Q74 146 92 148"); a.path("M88 158Q88 142 104 144Q132 152 160 144Q178 142 178 158Q178 180 162 178Q148 168 133 168T104 178Q88 180 88 158Z", "#4a4d58", "#101116"); a.dot(105, 160, 8, "#23262c")
    for dx, dy, c in ((0, -6, "#ecc63a"), (6, 0, "#4a86d8"), (0, 6, "#d8453c"), (-6, 0, "#3fa85a")): a.dot(161 + dx, 159 + dy, 3.3, c)


def amigacdtv(a):
    a.shadow(96, 140, 88, 11)
    a.path("M24 52H168L182 84H10Z", "#2a2d34", "#000"); a.box(10, 84, 172, 48, 4, "#1b1d22", "#000"); a.box(20, 92, 82, 14, 2, "#30343c", "#000", 1.6); a.stroke("M26 99H96", "#8b91a0", 1.6)
    a.box(110, 92, 62, 17, 2, "#0b2a1c", "#000", 1.6); a.rect(116, 98, 12, 5, "#4fe08a"); a.rect(132, 98, 12, 5, "#4fe08a"); a.rect(148, 98, 16, 5, "#4fe08a")
    for i in range(6): a.box(22 + i * 14, 115, 10, 7, 1.5, "#5b616d", sw=1.1)
    a.dot(160, 120, 6, "#8b91a0"); a.box(104, 148, 64, 24, 5, "#23262c", "#000")
    for i in range(6): a.dot(130 + (i % 3) * 13, 155 + (i // 3) * 10, 3.2, "#8b91a0")
    a.dot(115, 160, 6.5, "#4b515d")


def msx(a):
    a.shadow(96, 148, 88, 10)
    a.path("M26 54H166L184 124V140H8V124Z", "#2b2e35", "#000"); a.path("M8 124H184V138Q184 144 178 144H14Q8 144 8 138Z", "#1d1f24", "#000"); a.stroke("M28 57H164", "#fff", 1.6, .35)
    a.box(100, 60, 58, 14, 2, "#101216", "#000"); a.rect(106, 65, 46, 4, "#050607"); a.rect(32, 62, 34, 7, "#4a86d8", 1)
    keyboard(a, 24, 82, 112, (15, 14, 14, 13), "#d6d8dc", h=8); a.raw('<rect x="46" y="121.500" width="66" height="7" rx="2" fill="#d6d8dc" stroke="#6b7484"/>')
    a.path("M151 88H161V98H171V108H161V118H151V108H141V98H151Z", "#4a86d8")


def pc(a):
    a.shadow(96, 176, 84, 9)
    a.box(16, 92, 160, 40, 5, "#ded8c6", "#7a7462"); a.box(104, 99, 60, 11, 2, "#c6bfa9", "#7a7462", 1.4); a.rect(110, 103.5, 48, 2.6, "#3a3f49"); a.box(104, 115, 34, 8, 2, "#c6bfa9", "#7a7462", 1.2); a.vents(26, 102, 50, 5, 5, "#a39c86", 2); a.dot(152, 119, 2.6, "#52d64a"); a.dot(161, 119, 2.6, "#ff9a3c")
    a.box(42, 8, 108, 80, 8, "#e6e0cf", "#7a7462"); a.box(52, 17, 88, 60, 5, "#15171b", "#000"); a.rect(58, 22, 76, 50, "#06120a")
    a.stroke("M64 32H72L68 37M78 32L84 37L78 42", "#6fe08a", 2.6); a.stroke("M90 42H100", "#6fe08a", 3); a.gloss("M58 22H134L58 58Z", .1)
    a.path("M24 142H168L180 170H12Z", "#ded8c6", "#7a7462"); keyboard(a, 28, 146, 136, (18, 17, 16), "#f7f4ea", h=5.4)


def arcade_makers():
    return {
        "mame": lambda a: arcade(a, "#2b3a7a", "#e8c02e", "#f7d23c"),
        "fbneo": lambda a: arcade(a, "#23262c", "#e0482a", "#f0622e", "#e07a3c"),
        "atomiswave": lambda a: arcade(a, "#c9cdd6", "#4a86d8", "#4a86d8", "#3f6fb8"),
        "naomi": lambda a: arcade(a, "#e6e8ec", "#e0622e", "#f08a3c", "#5fb0ea"),
        "naomi2": lambda a: arcade(a, "#e6e8ec", "#2f7fc0", "#3f9fe0", "#8f6fd0"),
        "systemsp": lambda a: arcade(a, "#d6d8dc", "#3fa85a", "#4fc06a", "#5fd0b0"),
    }


DRAW = {"megadrive": megadrive, "msu-md": megadrive, "sega32x": sega32x, "segacd": segacd, "mastersystem": mastersystem, "sg-1000": sg1000,
        "saturn": saturn, "dreamcast": dreamcast, "psx": psx, "psp": psp, "nes": nes, "fds": fds, "snes": snes, "snes-msu1": snes,
        "sufami": snes, "satellaview": satellaview, "n64": n64, "n64dd": n64dd, "gb": gb, "gbc": gbc, "sgb": sgb, "gba": gba, "nds": nds,
        "virtualboy": virtualboy, "pokemini": pokemini, "gameandwatch": gameandwatch, "gamegear": gamegear, "atarilynx": lynx,
        "ngp": ngp, "ngpc": ngpc, "wonderswan": wonderswan, "wonderswancolor": wonderswancolor, "pcengine": pcengine, "pce-cd": pcecd,
        "neogeo": neogeo, "neogeocd": neogeocd, "atari2600": atari2600, "c64": c64, "amiga": amiga500, "amiga500": amiga500,
        "amiga1200": amiga1200, "amigacd32": amigacd32, "amigacdtv": amigacdtv, "msx": msx, "pc": pc, **arcade_makers()}


def drawings():
    """Theme name of a system -> its picture as SVG"""
    out = {}
    for name, draw in DRAW.items():
        art = Art()
        draw(art)
        out[name] = art.svg()
    return out
