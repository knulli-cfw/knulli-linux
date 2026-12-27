# NoGGy 0.7

Test build for the **TrimUI Smart Pro**. It goes on top of the official Knulli release of 2026/05/11, or over an older NoGGy, using drag and drop. Unzip it and start with `READ ME FIRST.txt`.

0.3.1 installed and ran on a real console. **The new parts of 0.4 to 0.6 have not been confirmed on one yet.** If it won't start, put the SD card in a computer and delete `boot/overlay` on the KNULLI drive.

New in 0.7:
- Our own build of the PSP emulator (PPSSPP 1.19.3), tuned for this processor, with small speed-ups and a crash fix. The original stays installed as PSP EMULATOR VERSION: Original
- PSP ENGINE: New runs game code with PPSSPP's newer engine, with later upstream fixes added. Off by default
- PSP CLOCK: Adaptive slows the emulated PSP down a little while a game can't keep up. Off by default
- A log of what limits a PSP game, for NoGGy Report
- The theme uses one font and one text size everywhere. Since 0.6.2 it shows a drawing of the real console for 51 systems

New in 0.6:
- The first install clears all saved emulator settings, so these defaults are used everywhere. Undo brings the old ones back

New in 0.5, for PlayStation, PSP and N64, all at normal resolution:
- PlayStation also runs at 2000 MHz, and drops a picture when the sound is about to break up
- PSP checks unchanged textures less often, draws curves with fewer triangles and uses a bigger sound buffer
- N64 has a bigger sound buffer, and its backup emulator drops late pictures
- No borders or screen filters in PlayStation and N64 games

New in 0.4:
- CPU at 2000 MHz in Dreamcast, Naomi, Atomiswave, N64, PSP and Saturn games. The chip's own table has this speed; Knulli normally stops at 1608 MHz
- GPU BOOST: the graphics chip holds its normal top speed (700 MHz) in Dreamcast, Naomi, Atomiswave, N64 and PSP games. Knulli's own `gpu_boost` service can't work on this chip
- Both can be changed per system or per game in the menus
- Wi-Fi power saving is off, for a connection that answers faster
- Knulli's anonymous usage report is off (Undo turns it back on)
- NoGGy Report shows the real speeds and heat one minute into the last game

New in 0.3:
- The installer shows its progress and says clearly whether it worked
- Shorter emulator list: the best one for each system, with a backup only where it helps
- Old picks for emulators that are gone go back to automatic
- Saturn uses the emulator that is actually on this console

From 0.2:
- Dreamcast, Naomi and Atomiswave use standalone Flycast, set up for speed over looks: late pictures are skipped so sound and controls don't wait, slower emulated CPU, lower resolution, no shadows
- Those options are in the menus, so you can change them
- CPU boost in Dreamcast and N64 games

From 0.1:
- Newer PlayStation emulator, with working frame skip and drawing on a second CPU core
- Full CPU speed in Dreamcast, N64 and PlayStation games
- Small PSP and N64 speed tweaks
- NoGGy XP theme
- Shorter system list (dropped emulators are hidden, not erased)

Emulator source: [PCSX ReARMed](https://github.com/libretro/pcsx_rearmed) at `739260736b4d6ab22921ffd2391762476199c434` and [Flycast Xtreme](https://github.com/metallic77/flycast) at `603814c9f73b773c455d9a497f389d2f93a257fd`, and [PPSSPP](https://github.com/hrydgard/ppsspp) at `e49c0bd8836a8a8f678565357773386f1174d3f5` (GPL 2 or later), with the patches and build settings in this repository (the `noggy/update` folder has the build script).

# YouTube add-on

`NoGGy-YouTube.zip` adds a YouTube player to Ports. It works with or without NoGGy. Drag its `roms` and `system` folders onto the console's shared folder, restart, and open Ports > YouTube with Wi-Fi on. Not tested on a real console yet. It's an unofficial player built on [yt-dlp](https://github.com/yt-dlp/yt-dlp) and Knulli's own mpv.
