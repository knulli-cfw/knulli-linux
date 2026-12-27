# NoGGy for the TrimUI Smart Pro

A faster, simpler version of [Knulli](https://knulli.org) for the original **TrimUI Smart Pro**, with a retro desktop look. It goes on top of the official Knulli release, using drag and drop, and can be undone from the console.

![The desktop, a game list, the main menu and the cover view](noggy/images/theme.png)

## Download

**[NoGGy 0.7 for the TrimUI Smart Pro](https://github.com/noggy35-eng/knulli-linux-NoGGy/raw/knulli-main/noggy/download/NoGGy-0.7-smart-pro.zip)** ([what's new in each version](noggy/download/README.md))

This is a hobby project and a test version. Earlier versions run on a real Smart Pro, but **0.7 hasn't been tried on one yet**. Back up your saves first.

## What's different

**Faster games**
- The processor runs at up to 2000 MHz in the heavy systems. Knulli normally stops at 1608 MHz.
- The graphics chip holds its normal top speed in 3D games.
- **PSP:** its own build of PPSSPP, tuned for this processor. Two new options, PSP ENGINE and PSP CLOCK, are there for games that still run slowly.
- **Dreamcast, Naomi and Atomiswave:** Flycast, set up for speed over looks.
- **PlayStation:** a newer PCSX ReARMed that draws on a second processor core.
- **Nintendo 64:** tuned for steadier sound and speed.

**Simpler**
- 79 systems in the menus instead of 184, most with one good emulator each.
- The others are hidden, not erased, and your games stay on the card.

**A new look**
- A blue-and-green desktop theme with a taskbar, windows and a drawing of the console for 51 systems.
- Also available [by itself](https://github.com/noggy35-eng/es-theme-noggy-retro-desktop), for any Knulli console.

**Extras**
- An installer that checks everything first and says clearly whether it worked.
- NoGGy Report, which shows how fast and how warm the console really ran.
- An optional [YouTube player](noggy/download/README.md#youtube-add-on) for Ports. Not tested on a real console yet.
- Wi-Fi power saving and Knulli's anonymous usage report are turned off.

## How it runs so far

On a real Smart Pro, with versions before 0.7:

| Game | Result |
|---|---|
| Colin McRae Rally 2.0 (Dreamcast) | Smooth |
| 18 Wheeler (Dreamcast) | Much better, with its own setting built in |
| California Speed (Nintendo 64) | Good |
| GTA: Liberty City Stories (PSP) | Much smoother, still slows down in heavy traffic. That's what 0.7 works on |

## Install

You need a TrimUI Smart Pro with the **official Knulli release of 2026/05/11**. The installer checks this and changes nothing if yours is different.

1. Unzip the download on your computer.
2. Drag the `roms`, `system` and `themes` folders into the console's shared folder, and say yes to merging.
3. Restart the console and run **Ports > Install NoGGy**.

The first install sets every emulator back to NoGGy's settings. Games and saves aren't touched.

**To go back:** run **Ports > Undo NoGGy**, which also restores your old settings.

**If the console won't start:** put the SD card in a computer, open the drive called KNULLI and delete the file `overlay` in its `boot` folder.

## For developers

This is a fork of [knulli-cfw/distribution](https://github.com/knulli-cfw/distribution). The changes are mostly in these places:

| Folder | What's in it |
|---|---|
| `noggy/update` | The installer, undo and report, and the script that builds the download |
| `noggy/ppsspp` | How the PSP emulator is built and tested |
| `noggy/youtube` | The YouTube player |
| `board/allwinner/a133` | Emulator patches and speed settings for this chip |
| `package/themes/es-theme-noggy-xp` | The theme |

Everything else works as described in Knulli's own [documentation](https://knulli.org).

## Credits

- [Knulli](https://knulli.org) and [Batocera](https://batocera.org), which this is built on
- [PPSSPP](https://github.com/hrydgard/ppsspp), [Flycast](https://github.com/flyinghead/flycast) and its [Xtreme version](https://github.com/metallic77/flycast), [PCSX ReARMed](https://github.com/libretro/pcsx_rearmed) and the teams behind all the other emulators
- Made with help from [Claude Code](https://claude.com/claude-code)

NoGGy is a free fan project. It isn't made by or connected to Knulli, TrimUI, Microsoft or any console maker, so please don't ask the Knulli team for help with it. No games or BIOS files are included.

Licences are the same as Knulli's: see [COPYING](COPYING) and the licence of each package. The theme has [its own licence](https://github.com/noggy35-eng/es-theme-noggy-retro-desktop/blob/main/LICENSE).
