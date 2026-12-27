# NoGGy 0.1

First NoGGy test build for the **TrimUI Smart Pro**. It goes on top of the official Knulli release of 2026/05/11, using drag and drop. Unzip it and start with `READ ME FIRST.txt`.

**Not tested on a real console yet.** If it won't start, put the SD card in a computer and delete `boot/overlay` on the KNULLI drive.

What's in it:
- Newer PlayStation emulator, with working frame skip and drawing on a second CPU core
- Dreamcast emulator tuned for this chip, plus smoother frame handling
- Full CPU speed in Dreamcast, N64 and PlayStation games
- Small PSP and N64 speed tweaks
- NoGGy XP theme
- Shorter system list (dropped emulators are hidden, not erased)

Emulator source: [PCSX ReARMed](https://github.com/libretro/pcsx_rearmed) at `739260736b4d6ab22921ffd2391762476199c434` and [Flycast Xtreme](https://github.com/metallic77/flycast) at `603814c9f73b773c455d9a497f389d2f93a257fd`, with the patches and build settings in this repository (the `noggy/update` folder has the build script).

# YouTube add-on

`NoGGy-YouTube.zip` adds a YouTube player to Ports. It works with or without NoGGy 0.1. Drag its `roms` and `system` folders onto the console's shared folder, restart, and open Ports > YouTube with Wi-Fi on. Not tested on a real console yet. It's an unofficial player built on [yt-dlp](https://github.com/yt-dlp/yt-dlp) and Knulli's own mpv.
