#!/usr/bin/env python3
"""Draws every picture used by the NoGGy XP theme.

All artwork is original and drawn by this script. Nothing is copied from
Windows. Run it only when you want to change the look; the finished pictures
are already saved in theme/art and theme/icons, so a normal build skips this.

    python3 generate-artwork.py            (needs rsvg-convert, python3-yaml and Pillow)
"""
import concurrent.futures, html, io, os, subprocess, sys
import yaml
from PIL import Image
import consoles

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, "theme", "art")
ICONS = os.path.join(HERE, "theme", "icons")
SYSTEMS = os.path.join(HERE, "../../emulationstation/knulli-es-system/es_systems.yml")
FONT = "DejaVu Sans Condensed"


def render(svg, path, w, h):
    png = subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h)],
                         input=svg.encode(), stdout=subprocess.PIPE, check=True).stdout
    img = Image.open(io.BytesIO(png))
    if path.endswith(".jpg"):
        img.convert("RGB").save(path, quality=88, optimize=True)
    else:
        img.save(path, optimize=True)


def svg(w, h, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}"><defs>{defs}</defs>{body}</svg>')


def grad(name, stops, horizontal=False):
    d = 'x1="0" y1="0" x2="1" y2="0"' if horizontal else 'x1="0" y1="0" x2="0" y2="1"'
    s = "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>'
                for o, c, a in [(x + (1,))[:3] for x in stops])
    return f'<linearGradient id="{name}" {d}>{s}</linearGradient>'


def shade(color, f):
    """f > 0 mixes with white, f < 0 mixes with black."""
    c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    t = 255 if f > 0 else 0
    return "#" + "".join(f"{round(v + (t - v) * abs(f)):02x}" for v in c)


# ---------------------------------------------------------------- desktop

TITLE = [(0, "#0f5fe0"), (.05, "#5b9bff"), (.12, "#2a72ee"), (.3, "#0b55e0"),
         (.75, "#0a5cf0"), (.93, "#0b62f8"), (1, "#0640b8")]
BAR = [(0, "#1c49b8"), (.04, "#5f97f5"), (.12, "#2f6ae0"), (.3, "#245edb"),
       (.85, "#2561dd"), (1, "#173f9c")]


def wallpaper():
    defs = (grad("sky", [(0, "#2a6fd6"), (.55, "#7fb4f0"), (1, "#d3e8fb")])
            + grad("back", [(0, "#8cc63f"), (1, "#4f9a24")])
            + grad("front", [(0, "#9bd23c"), (.45, "#66b02a"), (1, "#357c17")])
            + '<filter id="b" x="-40%" y="-90%" width="180%" height="280%"><feGaussianBlur stdDeviation="13"/></filter>'
              '<filter id="s" x="-50%" y="-300%" width="200%" height="700%"><feGaussianBlur stdDeviation="34"/></filter>'
              '<clipPath id="cf"><path d="M0 455 C230 385 500 400 760 490 S1130 590 1280 560 V720 H0Z"/></clipPath>'
              '<clipPath id="cb"><path d="M560 520 C760 420 1010 400 1280 470 V720 H560Z"/></clipPath>')
    clouds = ""
    for x, y, k, o in [(190, 120, 1, .75), (760, 80, .8, .6), (1080, 190, 1.15, .7),
                       (480, 250, .7, .55), (30, 300, .6, .5), (900, 310, .5, .5)]:
        clouds += (f'<g transform="translate({x} {y}) scale({k})" opacity="{o}" fill="#fff" filter="url(#b)">'
                   '<ellipse rx="150" ry="22"/><ellipse cx="-50" cy="-20" rx="62" ry="28"/>'
                   '<ellipse cx="34" cy="-28" rx="78" ry="34"/><ellipse cx="120" cy="6" rx="90" ry="16"/></g>')
    return svg(1280, 720, f'''<rect width="1280" height="720" fill="url(#sky)"/>{clouds}
      <path d="M560 520 C760 420 1010 400 1280 470 V720 H560Z" fill="url(#back)"/>
      <g clip-path="url(#cb)"><ellipse cx="1040" cy="455" rx="190" ry="20" fill="#d4f07a" opacity=".45" filter="url(#s)"/></g>
      <path d="M0 455 C230 385 500 400 760 490 S1130 590 1280 560 V720 H0Z" fill="url(#front)"/>
      <g clip-path="url(#cf)"><ellipse cx="330" cy="450" rx="300" ry="34" fill="#d4f07a" opacity=".55" filter="url(#s)"/>
      <ellipse cx="820" cy="660" rx="380" ry="50" fill="#1f5c0c" opacity=".4" filter="url(#s)"/></g>''', defs)


def taskbar():
    return svg(64, 56, '<rect width="64" height="56" fill="url(#g)"/>', grad("g", BAR))


def tray():
    return svg(64, 56, '<rect width="64" height="56" fill="url(#g)"/><rect width="1.5" height="56" fill="#0c3f94"/>'
               '<rect x="1.5" width="1.5" height="56" fill="#5cc4ff" opacity=".7"/>',
               grad("g", [(0, "#0b77e0"), (.05, "#53bdfa"), (.14, "#189ff0"), (.4, "#129ae9"), (.85, "#149bee"), (1, "#0a6dc4")]))


def start():
    # A four-colour game pad cross, not the Windows flag
    pad = ""
    for x, y, c in [(11, 0, "#ff6a3c"), (0, 11, "#4da3ff"), (22, 11, "#ffd23c"), (11, 22, "#a8e05a")]:
        pad += (f'<circle cx="{x + 6}" cy="{y + 6}" r="6.6" fill="{shade(c, -.35)}"/>'
                f'<circle cx="{x + 6}" cy="{y + 5.4}" r="6" fill="{c}"/>'
                f'<ellipse cx="{x + 5}" cy="{y + 3}" rx="3.2" ry="1.9" fill="#fff" opacity=".65"/>')
    return svg(160, 56, f'''<path d="M0 0 H146 Q160 6 160 28 T146 56 H0Z" fill="url(#g)"/>
      <path d="M0 0 H146 Q160 6 160 28 T146 56 H0Z" fill="url(#r)"/>
      <path d="M0 3 H142" stroke="#c8f3b0" stroke-width="3" opacity=".55"/>
      <g transform="translate(15 10.5)">{pad}</g>
      <g font-family="{FONT}" font-weight="bold" font-style="italic" font-size="30">
      <text x="59.5" y="39.5" fill="#1b4d14" opacity=".75">start</text><text x="58" y="38" fill="#fff">start</text></g>''',
               grad("g", [(0, "#3c8f37"), (.08, "#7fd06f"), (.2, "#4aa943"), (.5, "#3a9634"), (.85, "#3fa138"), (1, "#256b20")])
               + grad("r", [(0, "#000", 0), (.86, "#000", 0), (1, "#0c3a08", .55)], True))


def buttons():
    def b(x, c, glyph):
        return (f'<g transform="translate({x} 0)"><rect x="1" y="1" width="30" height="30" rx="4.5" fill="{c}" stroke="#fff" stroke-width="1.6"/>'
                f'<rect x="3" y="3" width="26" height="12" rx="3" fill="#fff" opacity=".28"/>{glyph}</g>')
    return svg(102, 32,
               b(0, "#2a66e6", '<rect x="8" y="21" width="10" height="4" fill="#fff"/>')
               + b(35, "#2a66e6", '<path d="M8 8H24V24H8Z M8 9.5H24" fill="none" stroke="#fff" stroke-width="3"/>')
               + b(70, "#e0482a", '<path d="M9 9L23 23M23 9L9 23" stroke="#fff" stroke-width="3.6" stroke-linecap="round"/>'))


def window():
    """Nine-patch window: 48 px of title bar on top, 4 px of blue border elsewhere (corners are 48x48)."""
    return svg(144, 144, '''<path d="M0 144V12Q0 0 12 0H132Q144 0 144 12V144Z" fill="#0a4fd8"/>
      <path d="M0 48V12Q0 0 12 0H132Q144 0 144 12V48Z" fill="url(#g)"/>
      <rect x="4" y="48" width="136" height="92" fill="#ece9d8"/>
      <path d="M1 144V48M143 144V48M0 143H144" stroke="#0a2f9c" stroke-width="2" fill="none"/>
      <path d="M3 140V48" stroke="#3f82ff" stroke-width="1" fill="none"/>''', grad("g", TITLE))


def menuframe():
    """Nine-patch behind the pop-up menus: soft shadow, blue frame, caption bar with a red X (corners are 48x48).

    The menu program starts drawing 32 px in from the edge, so the caption fits in the space above that."""
    return svg(144, 144, '''<rect x="24" y="8" width="96" height="116" rx="8" fill="#000" opacity=".55" filter="url(#b)"/>
      <path d="M27 118V11Q27 3 35 3H109Q117 3 117 11V118Z" fill="#0a4fd8"/>
      <path d="M27 32V11Q27 3 35 3H109Q117 3 117 11V32Z" fill="url(#g)"/>
      <path d="M27.500 32V117.500H116.500V32" stroke="#0a2f9c" stroke-width="1" fill="none"/>
      <rect x="31" y="32" width="82" height="82" fill="#f3f1e6"/>
      <rect x="97" y="7.500" width="17" height="17" rx="3" fill="#e0482a" stroke="#fff" stroke-width="1.300"/>
      <path d="M101.500 12L109.500 20M109.500 12L101.500 20" stroke="#fff" stroke-width="2.200" stroke-linecap="round"/>''',
               grad("g", TITLE) + '<filter id="b" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="4.5"/></filter>')


# The menu program colours the next few itself, so they are plain white shapes on a clear background.

def pushbutton(sel):
    fill = ".999" if sel else ".07"
    return svg(48, 48, f'<rect x="1.500" y="1.500" width="45" height="45" rx="6" fill="#fff" fill-opacity="{fill}" stroke="#fff" stroke-width="2"/>')


def textbox(active):
    return svg(48, 48, f'<rect x="1" y="1" width="46" height="46" fill="#fff" stroke="{"#e59700" if active else "#7f9db9"}" stroke-width="2"/>')


def switch(on):
    tick = '<path d="M13 24L21 32L35 14" fill="none" stroke="#ffffff" stroke-width="6"/>' if on else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'
            f'<rect x="6" y="6" width="36" height="36" fill="none" stroke="#ffffff" stroke-width="3"/>{tick}</svg>')


def slider():
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 48 48">'
            '<path d="M14 5H34V32L24 43L14 32Z" fill="#ffffff"/></svg>')


def paneheader():
    return svg(320, 40, '<path d="M0 40V8Q0 0 8 0H312Q320 0 320 8V40Z" fill="url(#g)"/>'
               '<circle cx="298" cy="20" r="11" fill="#fff" stroke="#b6c8f0" stroke-width="1.5"/>'
               '<path d="M293 19L298 14L303 19M293 26L298 21L303 26" fill="none" stroke="#215dc6" stroke-width="2.4"/>',
               grad("g", [(0, "#ffffff"), (1, "#c6d3f7")], True))


def toolbar(arrows=True):
    arrows = '''
      <circle cx="28" cy="23" r="16" fill="url(#g)" stroke="#2c7a1f" stroke-width="1.5"/>
      <path d="M36 23H22M28 16L21 23L28 30" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="68" cy="23" r="14" fill="#d9dbd2" stroke="#b5b8aa" stroke-width="1.5"/>
      <path d="M61 23H74M69 17L75 23L69 29" fill="none" stroke="#fff" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="93" y="7" width="1.5" height="32" fill="#cfcab6"/>''' if arrows else ""
    return svg(900 if arrows else 64, 48, f'''<rect width="900" height="48" fill="url(#t)"/><rect y="46.5" width="900" height="1.5" fill="#d8d2bd"/>{arrows}''',
               grad("t", [(0, "#fbfaf6"), (1, "#ece9d8")]) + grad("g", [(0, "#a6e58c"), (.5, "#4bb53a"), (1, "#2f8f22")]))


def tile():
    return svg(32, 32, '<rect x="1" y="1" width="30" height="30" rx="3" fill="#fff"/>')


def boot():
    dots = ""
    for x, y, c in [(75, 0, "#ff6a3c"), (0, 75, "#4da3ff"), (150, 75, "#ffd23c"), (75, 150, "#a8e05a")]:
        dots += (f'<circle cx="{x + 40}" cy="{y + 40}" r="42" fill="{shade(c, -.35)}"/><circle cx="{x + 40}" cy="{y + 37}" r="40" fill="{c}"/>'
                 f'<ellipse cx="{x + 34}" cy="{y + 20}" rx="22" ry="12" fill="#fff" opacity=".55"/>')
    return svg(1280, 720, f'''<rect width="1280" height="720"/><g transform="translate(525 130)">{dots}</g>
      <g font-family="{FONT}" fill="#fff"><text x="635" y="452" text-anchor="middle" font-size="76" font-weight="bold">NoGGy<tspan
      font-size="44" dx="10" dy="-26" fill="#ff8a3c">xp</tspan></text></g>''')


def folder():
    return svg(48, 48, FOLDER, FOLDER_DEFS)


FOLDER_DEFS = grad("fb", [(0, "#f7d774"), (1, "#d9a32c")]) + grad("ff", [(0, "#fff3b8"), (1, "#f3c74e")])
FOLDER = ('<path d="M4 12Q4 9 7 9H18L22 13H41Q44 13 44 16V38H4Z" fill="url(#fb)" stroke="#a8781a" stroke-width="1.4"/>'
          '<path d="M2 20H46L43 40H5Z" fill="url(#ff)" stroke="#b98a22" stroke-width="1.4"/>')


def battery(level):
    """level: 0..4 bars, or 'c' for charging."""
    n = 4 if level == "c" else level
    col = "#ff5a3c" if n <= 1 else "#ffffff"
    bars = "".join(f'<rect x="{8 + i * 9.2}" y="14" width="7" height="20" rx="1" fill="{col}"/>' for i in range(n))
    bolt = ('<path d="M29 4L15 26H24L19 44L35 21H26Z" fill="#ffd83c" stroke="#7a5200" stroke-width="1.6"/>'
            if level == "c" else "")
    return svg(54, 48, f'<rect x="3" y="9" width="44" height="30" rx="4" fill="#0a4a8c" fill-opacity=".45" stroke="#fff" stroke-width="3"/>'
               f'<rect x="48" y="18" width="5" height="12" rx="1.5" fill="#fff"/>{bars}{bolt}')


def wifi(off=False):
    body = ('<g fill="none" stroke="#fff" stroke-width="4.4" stroke-linecap="round"><path d="M6 19Q24 3 42 19"/>'
            '<path d="M13 27Q24 17 35 27"/></g><circle cx="24" cy="36" r="4.6" fill="#fff"/>')
    if off:
        body = '<path d="M24 4L28 18L44 27V32L28 28L27 38L32 42V45L24 43L16 45V42L21 38L20 28L4 32V27L20 18Z" fill="#fff"/>'
    return svg(48, 48, body)


def glyph(path):
    return svg(48, 48, f'<g fill="none" stroke="#fff" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">{path}</g>')


GLYPHS = {   # menu icons, drawn in white because the menu program colours them itself
    "system": '<rect x="5" y="7" width="38" height="26" rx="3"/><path d="M24 33V41M14 42H34"/>',
    "updates": '<path d="M24 6V30M13 20L24 31L35 20M8 41H40"/>',
    "controllers": '<path d="M14 14H34Q44 14 44 27T36 36L31 30H17L12 36Q4 40 4 27T14 14Z"/><path d="M14 19V26M10.500 22.500H17.500M34 22.500H34.1"/>',
    "games": '<path d="M9 5H39V43H9Z"/><path d="M16 12H32V24H16Z M18 34H30"/>',
    "ui": '<path d="M24 6C12 6 5 14 5 24S13 42 22 42C27 42 24 36 26 33S43 34 43 22C43 12 34 6 24 6Z"/><path d="M15 21H15.1M23 14H23.1M33 18H33.1"/>',
    "sound": '<path d="M6 18H14L25 8V40L14 30H6Z"/><path d="M32 17Q37 24 32 31M38 11Q47 24 38 37"/>',
    "network": '<circle cx="24" cy="24" r="18"/><path d="M6 24H42M24 6Q12 24 24 42M24 6Q36 24 24 42"/>',
    "scraper": '<circle cx="20" cy="20" r="13"/><path d="M30 30L42 42"/>',
    "advanced": '<circle cx="24" cy="24" r="7"/><path d="M24 5V11M24 37V43M5 24H11M37 24H43M10.500 10.500L15 15M33 33L37.500 37.500M37.500 10.500L33 15M15 33L10.500 37.500"/>',
    "quit": '<path d="M24 5V23M14 11A17 17 0 1 0 34 11"/>',
    "restart": '<path d="M40 24A16 16 0 1 1 34 11M35 3V12H26"/>',
    "manual": '<path d="M24 11Q15 5 5 9V39Q15 35 24 41Q33 35 43 39V9Q33 5 24 11V41"/>',
    "trophy": '<path d="M14 6H34V20Q34 30 24 30T14 20ZM14 10H6Q6 21 15 22M34 10H42Q42 21 33 22M24 30V38M15 42H33"/>',
    "plane": '<path d="M24 5L28 19L43 28V32L28 28L27 38L32 43H16L21 38L20 28L5 32V28L20 19Z"/>',
}

# ---------------------------------------------------------------- desktop icons (one per system)

MAKER = {"Nintendo": "#d8343c", "Sega": "#1f6fd0", "Sony": "#5a6fb5", "Atari": "#c8542a", "NEC": "#e07a28",
         "SNK": "#d9a514", "Commodore": "#7a62c0", "Microsoft": "#3f9b46", "Bandai": "#2aa0a8", "Arcade": "#b03a9c",
         "Sinclair": "#444c58", "Apple": "#4f9f64", "Coleco": "#3d7bb8", "Amstrad": "#3f8f6f", "Sharp": "#b8485c"}
SPARE = ["#3d86c6", "#c0632f", "#5b9e46", "#8a5fb8", "#c04870", "#2f9c96", "#a98a2a", "#6273a0"]

DISC = {"dreamcast", "naomi_gd", "segacd", "psx", "ps2", "ps3", "ps4", "pcenginecd", "pcfx", "neogeocd", "saturn", "jaguarcd",
        "gamecube", "wii", "wiiu", "3do", "amigacd32", "amigacdtv", "cdi", "xbox", "xbox360", "psp", "chihiro", "naomi2"}
WIDE = {"gba", "psp", "gamegear", "lynx", "ngp", "ngpc", "wswan", "wswanc", "psvita", "ngage", "gp32", "arduboy", "supervision"}

LABEL = {"snes": "SNES", "nes": "NES", "n64": "N64", "n64dd": "64DD", "psx": "PS1", "ps2": "PS2", "ps3": "PS3", "ps4": "PS4",
         "psp": "PSP", "dreamcast": "DC", "megadrive": "MD", "mastersystem": "SMS", "gamegear": "GG", "segacd": "MCD",
         "sega32x": "32X", "pcengine": "PCE", "pcenginecd": "PCE", "supergrafx": "SGX", "pcfx": "FX", "neogeo": "NEO",
         "neogeocd": "NEO", "virtualboy": "VB", "saturn": "SAT", "gamecube": "GC", "wii": "Wii", "nds": "DS", "3ds": "3DS",
         "atari2600": "2600", "atari5200": "5200", "atari7800": "7800", "atari800": "800", "atarist": "ST", "lynx": "LYNX",
         "jaguar": "JAG", "jaguarcd": "JAG", "colecovision": "CV", "intellivision": "INTV", "vectrex": "VEC", "fds": "FDS",
         "sg1000": "SG", "satellaview": "BS-X", "sufami": "ST", "wswan": "WS", "wswanc": "WSC", "ngp": "NGP", "ngpc": "NGPC",
         "pokemini": "MINI", "gb2players": "GB×2", "gbc2players": "GBC×2", "gameandwatch": "G&W", "lcdgames": "LCD",
         "amiga500": "A500", "amiga1200": "A1200", "amigacd32": "CD32", "amigacdtv": "CDTV", "amiga": "AMI", "dos": "DOS",
         "scummvm": "SVM", "zxspectrum": "ZX", "zx81": "ZX81", "amstradcpc": "CPC", "msx2+": "MSX2+", "msxturbor": "MSX R",
         "macintosh": "MAC", "windows": "WIN", "x68000": "X68K", "fbneo": "FBN", "mame": "MAME", "naomi": "NAOMI",
         "naomi2": "NAOMI2", "atomiswave": "ATOMIS", "systemsp": "SP", "daphne": "LASER", "singe": "SINGE", "pico8": "PICO",
         "tic80": "TIC", "openbor": "BOR", "easyrpg": "RPG", "prboom": "DOOM", "quake": "Q1", "quake2": "Q2", "quake3": "Q3",
         "cavestory": "CAVE", "msu-md": "MSU", "snes-msu1": "MSU", "sgb-msu1": "MSU", "supervision": "SV", "megaduck": "DUCK",
         "channelf": "CH F", "o2em": "ODY2", "videopacplus": "VP+", "vircon32": "V32", "wasm4": "W4", "lowresnx": "LNX",
         "thomson": "TO", "gx4000": "GX", "3do": "3DO", "arduboy": "ARDU", "pico": "PICO", "multivision": "MV", "uzebox": "UZE"}


def common(c):
    return (grad("c", [(0, shade(c, .45)), (.5, c), (1, shade(c, -.28))]) + grad("d", [(0, shade(c, -.2)), (1, shade(c, -.5))])
            + grad("w", [(0, "#ffffff"), (1, "#c9cfda")]) + grad("k", [(0, "#5a6270"), (1, "#22262e")])
            + grad("scr", [(0, "#bfe0ff"), (.5, "#4f97e6"), (1, "#1f57b0")])
            + '<filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feGaussianBlur stdDeviation="4"/></filter>')


def tag(text, x, y, w, size=34, fill="#fff", dark="#000"):
    text_px = max(len(text), 1) * size * .66
    fit = f'textLength="{w}" lengthAdjust="spacingAndGlyphs"' if text_px > w else ""
    t = html.escape(text)
    base = f'x="{x}" text-anchor="middle" font-family="{FONT}" font-weight="bold" font-size="{size}" {fit}'
    return f'<text {base} y="{y + 2}" fill="{dark}" opacity=".45">{t}</text><text {base} y="{y}" fill="{fill}">{t}</text>'


def ico_cart(c, label):
    return ('<rect x="38" y="30" width="122" height="142" rx="12" fill="#000" opacity=".45" filter="url(#sh)"/>'
            f'<path d="M44 22H148Q158 22 158 32V156H146V168H46V156H34V32Q34 22 44 22Z" fill="url(#w)" stroke="#6b7484" stroke-width="2.5"/>'
            '<path d="M60 168V157M76 168V157M92 168V157M108 168V157M124 168V157" stroke="#9aa3b2" stroke-width="4"/>'
            f'<rect x="48" y="44" width="96" height="92" rx="7" fill="url(#c)" stroke="{shade(c, -.45)}" stroke-width="2.5"/>'
            '<path d="M52 48H140V78Q96 92 52 78Z" fill="#fff" opacity=".3"/>'
            + tag(label, 96, 104, 84))


def ico_disc(c, label):
    return ('<ellipse cx="98" cy="106" rx="72" ry="70" fill="#000" opacity=".42" filter="url(#sh)"/>'
            '<circle cx="96" cy="94" r="74" fill="url(#w)" stroke="#737c8c" stroke-width="2.5"/>'
            '<path d="M96 94L38 48A74 74 0 0 1 84 21Z" fill="#a8e6ff" opacity=".8"/><path d="M96 94L154 140A74 74 0 0 1 108 167Z" fill="#ffd0ec" opacity=".8"/>'
            '<path d="M96 94L96 20A74 74 0 0 1 134 31Z" fill="#fff5b0" opacity=".7"/>'
            '<circle cx="96" cy="94" r="21" fill="#e8ecf4" stroke="#8c95a6" stroke-width="2"/><circle cx="96" cy="94" r="9" fill="#5f87b8"/>'
            f'<rect x="34" y="122" width="124" height="46" rx="8" fill="url(#c)" stroke="{shade(c, -.45)}" stroke-width="2.5"/>'
            '<rect x="38" y="125" width="116" height="17" rx="5" fill="#fff" opacity=".28"/>' + tag(label, 96, 157, 110))


def ico_handheld(c, label):
    return ('<rect x="46" y="18" width="108" height="164" rx="14" fill="#000" opacity=".42" filter="url(#sh)"/>'
            f'<path d="M54 12H138Q150 12 150 24V148Q150 176 122 176H54Q42 176 42 164V24Q42 12 54 12Z" fill="url(#c)" stroke="{shade(c, -.5)}" stroke-width="2.5"/>'
            '<rect x="53" y="24" width="86" height="72" rx="7" fill="url(#k)"/><rect x="62" y="32" width="68" height="56" fill="url(#scr)"/>'
            '<path d="M62 32H130L62 70Z" fill="#fff" opacity=".28"/>' + tag(label, 96, 70, 60, 26)
            + '<path d="M67 110H79V121H90V133H79V144H67V133H56V121H67Z" fill="#2a2e36"/>'
            '<circle cx="128" cy="117" r="9.500" fill="#f4f6fa" stroke="#444" stroke-width="2"/><circle cx="108" cy="131" r="9.500" fill="#f4f6fa" stroke="#444" stroke-width="2"/>'
            '<path d="M76 160L84 155M92 160L100 155" stroke="#2a2e36" stroke-width="5" stroke-linecap="round"/>')


def ico_wide(c, label):
    return ('<rect x="12" y="52" width="172" height="102" rx="34" fill="#000" opacity=".42" filter="url(#sh)"/>'
            f'<rect x="10" y="42" width="172" height="102" rx="34" fill="url(#c)" stroke="{shade(c, -.5)}" stroke-width="2.5"/>'
            '<path d="M28 58Q34 48 48 47H144Q158 48 164 58Z" fill="#fff" opacity=".4"/>'
            '<rect x="50" y="55" width="92" height="74" rx="7" fill="url(#k)"/><rect x="57" y="62" width="78" height="60" fill="url(#scr)"/>'
            '<path d="M57 62H135L57 102Z" fill="#fff" opacity=".28"/>' + tag(label, 96, 102, 70, 28)
            + '<path d="M26 82H33V89H40V98H33V105H26V98H19V89H26Z" fill="#2a2e36"/>'
            '<circle cx="167" cy="84" r="7.500" fill="#f4f6fa" stroke="#444" stroke-width="2"/><circle cx="156" cy="103" r="7.500" fill="#f4f6fa" stroke="#444" stroke-width="2"/>')


def ico_computer(c, label):
    return ('<ellipse cx="98" cy="166" rx="82" ry="16" fill="#000" opacity=".45" filter="url(#sh)"/>'
            '<path d="M72 126H120L128 144H64Z" fill="#aeb6c4" stroke="#6b7484" stroke-width="2"/>'
            '<rect x="24" y="14" width="144" height="114" rx="11" fill="url(#w)" stroke="#6b7484" stroke-width="2.5"/>'
            f'<rect x="38" y="27" width="116" height="82" rx="5" fill="url(#c)" stroke="{shade(c, -.5)}" stroke-width="2.5"/>'
            '<path d="M40 29H152L40 82Z" fill="#fff" opacity=".28"/>' + tag(label, 96, 80, 104)
            + '<circle cx="150" cy="119" r="4" fill="#52d64a" stroke="#2b7a26"/>'
            '<path d="M24 146H168L178 172H14Z" fill="url(#w)" stroke="#6b7484" stroke-width="2.5"/>'
            '<path d="M33 153H159M30 160H162M27 167H165" stroke="#7d8698" stroke-width="4" stroke-dasharray="9 4"/>')


def ico_arcade(c, label):
    return ('<rect x="44" y="24" width="112" height="156" rx="8" fill="#000" opacity=".42" filter="url(#sh)"/>'
            f'<path d="M42 10H150V52L142 58V104L158 122V176H34V122L50 104V58L42 52Z" fill="url(#c)" stroke="{shade(c, -.5)}" stroke-width="2.5"/>'
            '<rect x="48" y="16" width="96" height="32" rx="4" fill="#fff6c8" stroke="#c99a26" stroke-width="2"/>'
            + tag(label, 96, 41, 86, 25, "#8a1f1f", "#fff")
            + '<rect x="56" y="58" width="80" height="50" rx="4" fill="url(#k)"/><rect x="62" y="63" width="68" height="40" fill="url(#scr)"/>'
            '<path d="M62 63H130L62 92Z" fill="#fff" opacity=".28"/>'
            '<path d="M48 110H144L154 126H38Z" fill="#2c3038"/><path d="M68 119V108" stroke="#ddd" stroke-width="4"/><circle cx="68" cy="106" r="6.500" fill="#ff4a3c"/>'
            '<circle cx="104" cy="118" r="5" fill="#ffd83c"/><circle cx="120" cy="118" r="5" fill="#52d64a"/>'
            '<rect x="76" y="138" width="40" height="28" rx="3" fill="#23262d"/><path d="M88 146V158M104 146V158" stroke="#ffb03c" stroke-width="4"/>')


def ico_program(c, label):
    return ('<rect x="24" y="34" width="150" height="130" rx="8" fill="#000" opacity=".42" filter="url(#sh)"/>'
            '<path d="M20 160V34Q20 24 30 24H162Q172 24 172 34V160Z" fill="#fff" stroke="#0a3aa8" stroke-width="4"/>'
            '<path d="M22 52V34Q22 26 30 26H162Q170 26 170 34V52Z" fill="#1f66ea"/><path d="M26 32H166" stroke="#fff" stroke-width="5" opacity=".35"/>'
            '<rect x="149" y="32" width="15" height="15" rx="2.500" fill="#e0482a" stroke="#fff" stroke-width="1.500"/>'
            f'<rect x="32" y="64" width="128" height="84" rx="4" fill="url(#c)"/><path d="M32 64H160L32 118Z" fill="#fff" opacity=".25"/>'
            + tag(label, 96, 118, 114))


def ico_folder(inner):
    return ('<ellipse cx="98" cy="164" rx="80" ry="14" fill="#000" opacity=".45" filter="url(#sh)"/>'
            f'<g transform="translate(6 -4) scale(3.75)">{FOLDER}</g>{inner}')


STAR = '<path d="M112 72L125 101L157 104L133 125L140 157L112 140L84 157L91 125L67 104L99 101Z" fill="#ffd83c" stroke="#a86c00" stroke-width="4" stroke-linejoin="round"/>'
CLOCK = '<circle cx="114" cy="118" r="38" fill="#fff" stroke="#2a62c0" stroke-width="8"/><path d="M114 95V119L131 129" fill="none" stroke="#333" stroke-width="7" stroke-linecap="round"/>'
PAD = ('<path d="M66 88H130Q164 88 164 124T140 146L122 132H74L56 146Q32 160 32 124T66 88Z" fill="#4b525f" stroke="#20242b" stroke-width="3"/>'
       '<path d="M60 102H70V111H79V121H70V130H60V121H51V111H60Z" fill="#dfe4ee"/><circle cx="142" cy="108" r="7" fill="#ff5a3c"/><circle cx="128" cy="121" r="7" fill="#4da3ff"/>')
STACK = '<g transform="translate(62 72) scale(2)">' + FOLDER + '</g>'

SPECIAL = {"auto-allgames": ico_folder(PAD), "auto-favorites": ico_folder(STAR), "auto-lastplayed": ico_folder(CLOCK),
           "custom-collections": ico_folder(STACK), "default": ico_folder(PAD), "ports": ico_folder(PAD)}


def icons():
    todo = {}
    systems = yaml.safe_load(open(SYSTEMS))
    for i, (key, s) in enumerate(systems.items()):
        theme = s.get("theme") or key
        maker, hw = str(s.get("manufacturer")), s.get("hardware")
        c = next((v for k, v in MAKER.items() if maker.startswith(k)), SPARE[sum(map(ord, key)) % len(SPARE)])
        label = LABEL.get(key) or key.replace("_", " ").upper()[:7]
        if key in WIDE: f = ico_wide
        elif hw == "portable": f = ico_handheld
        elif key in DISC: f = ico_disc
        elif hw == "arcade": f = ico_arcade
        elif hw == "computer": f = ico_computer
        elif hw == "console": f = ico_cart
        else: f = ico_program
        todo[theme] = svg(192, 192, f(c, label), common(c))
    for k, body in SPECIAL.items():
        todo[k] = svg(192, 192, body, common("#3d86c6") + FOLDER_DEFS)
    todo.update(consoles.drawings())  # the real shape, for the systems that have one
    return todo


def main():
    jobs = [(wallpaper(), "wallpaper.jpg", 1280, 720), (taskbar(), "taskbar.png", 64, 56), (tray(), "tray.png", 64, 56),
            (start(), "start.png", 320, 112), (buttons(), "buttons.png", 204, 64), (window(), "window.png", 144, 144),
            (menuframe(), "menuframe.png", 144, 144), (pushbutton(0), "button.png", 48, 48), (pushbutton(1), "button-selected.png", 48, 48),
            (textbox(0), "textbox.png", 48, 48), (textbox(1), "textbox-active.png", 48, 48),
            (paneheader(), "paneheader.png", 640, 80),
            (toolbar(), "toolbar.png", 900, 48), (folder(), "folder.png", 48, 48),
            (toolbar(False), "toolbar-blank.png", 64, 48), (tile(), "tile.png", 32, 32), (boot(), "boot.png", 1280, 720),
            (svg(8, 8, '<rect width="8" height="8" fill="#fff"/>'), "white.png", 8, 8),
            (wifi(), "wifi.png", 48, 48), (wifi(True), "planemode.png", 48, 48), (battery("c"), "battery-charging.png", 54, 48)]
    jobs += [(battery(n), f"battery-{n}.png", 54, 48) for n in range(5)]
    jobs += [(glyph(p), f"menu-{n}.png", 64, 64) for n, p in GLYPHS.items()]
    for name, text in [("on", switch(1)), ("off", switch(0)), ("slider_knob", slider())]:
        with open(os.path.join(HERE, "theme", "resources", name + ".svg"), "w") as f:
            f.write(text + "\n")
    jobs = [(a, os.path.join(ART, b), w, h) for a, b, w, h in jobs]
    jobs += [(s, os.path.join(ICONS, k + ".png"), 192, 192) for k, s in icons().items()]
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda j: render(*j), jobs))
    print(len(jobs), "pictures written")


if __name__ == "__main__":
    main()
