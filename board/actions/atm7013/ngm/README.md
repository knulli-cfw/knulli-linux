# Actions ATM7013 / GL5201 (ATV5201) — "NGM" (NeoGeo mini) dev sysroot

Minimal Buildroot board (`configs/knulli-atm7013.board`) — **not** a full knulli image: no
`knulli-board.common`, no kernel/bootloader/ES. It produces a toolchain + glibc rootfs that runs as a
chroot on the **stock** firmware (Linux 3.0.8, glibc 2.13, 128 MB RAM), to host GPU (GLES2) software.

Current state / how-to: `/opt/fdata/ngm/MEMORY.md`. Full investigation history: `/opt/fdata/ngm/old_MEMORY.md`.

## Hardware facts
- CPU MIPS 74Kc, little-endian, o32, **real FPU** (hard-float OK), DSP ASE (unaligned `lwx` SIGILLs on 3.0.8: build with `-mno-dsp`, `-march=74kc` alone enables it).
- GPU **Vivante GC800** rev 0x4612; vendor `galcore` ("Vivante GPL kernel driver 2.0.0.0", arnova-era HAL ABI,
  ioctl buffers must be exactly 216 bytes). Load with the real parameters (from the Android firmware's init):
  `insmod /usr/local/modules/galcore.ko registerMemBase=0x102f8000 irqLine=14 contiguousBase=0x07740000 contiguousSize=0x400000`
  (pool = unused tail of fb1). Without these params galcore's default pool overwrites kernel text.
- Pad `atc260x-adckeypad` (/dev/input/event1): KEY codes 1..32 (C,A,D,B,SELECT,START), ABS_X vertical, ABS_Y horizontal.
  joydev js0 exposes 0 buttons on this kernel.

## Board specifics (why each setting exists)
- Kernel headers 3.2.102: lowest glibc accepts; device runs 3.0.8 (works in practice).
- `patches/glibc/0001-fstatat64-use-fstat64-for-empty-path.patch`: 3.0.8 returns EINVAL for
  `fstatat64(fd,"",AT_EMPTY_PATH)` (statx is ENOSYS) → glibc fstat()/ld.so break without it. Regenerated for glibc 2.43.
- ext4 image with `-O ^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit -b 4096`: 3.0's ext4 can't mount newer features.
- Device file rule: only `/vendor2` (exFAT SD) is written to → rootfs ships as `rootfs.ext4`, loop-mounted at /tmp/ngm by
  `fsoverlay/usr/bin/ngm-enter` (copy it next to the image: `sh /vendor2/ngm/ngm-enter [cmd]`).
- `batocera/package/batocera/utils/pacman/pacman.mk`: arch `$(error)` made conditional on BR2_PACKAGE_PACMAN (else mipsel can't parse).

## Prebuilt in fsoverlay (from /opt/fdata/ngm/src/{ra,mesa,sdl}-pkg)
- `usr/bin/retroarch`, Mesa etna `usr/lib/lib{EGL,GLESv1_CM,GLESv2,glapi}*` + `usr/lib/egl/egl_gallium.so`,
  vivante `usr/lib/libSDL2*` (shadows Buildroot's SDL2). All soft-float, like the toolchain.
- Buildroot adds `retroarch-assets` (`/usr/share/libretro/assets`) and `libretro-core-info` (`/usr/share/libretro/info`).
- Cores: `make atm7013-cores-drop` -> `cores-cache/drop/mips32r2-74kc-sf/cores` (profile `mips32r2-74kc-sf`).

## Built outside Buildroot so far (to be turned into packages)
Built with the 2024.11 toolchain at `/opt/fdata/knulli/knulli-linux/output/atm7013` (kept there; sources/scripts in `/opt/fdata/ngm/src`):
- **libetnaviv** (etna_viv attic) with ABI dir `include_ngm` = galcore_headers `include_arnova` + `GCABI_NGM_IFACE_SIZE 216`
  (viv_invoke bounce buffer). Tree `/tmp/opencode/etna_br`; prefix `/opt/fdata/ngm/src/etna-prefix`.
- **Mesa** laanwj/mesa `pre_rebase_2014_09` (9.3-devel, gallium etna, EGL fbdev) + `/opt/fdata/ngm/src/patches/mesa-etna-ngm.patch`:
  register renames, **SIN/COS fix** (2/π immediate was u32 → 0), etna winsys without DRI, shared glapi without DRI,
  **Vivante FB API shim in libEGL** (`eglfbvivante.c`, `EGL/eglvivante.h`) + fbdev accepts any window handle.
  Needs Python 2 + libxml2 for generators (docker image `ngm/py2`, `/opt/fdata/ngm/src/py2img`) — for the package,
  ship the generated sources. libtool relink trips Buildroot's -L/usr/lib check (`mesa-stage.sh` stages from .libs).
- **SDL 2.32.8**: `--enable-video-vivante --enable-video-opengles2`, no udev; patch to
  `src/core/linux/SDL_evdev_capabilities.c` so the NGM pad is classified as a joystick (6 buttons, 2 axes).
- **RetroArch 1.22.2** — now built with **this** board's toolchain (GCC 14.3 / glibc 2.43, `-mno-dsp`):
  `sh /opt/fdata/ngm/src/retroarch-configure.sh` + `sh /opt/fdata/ngm/src/retroarch-build.sh -j32`,
  `--enable-opengles --enable-egl --enable-vivante_fbdev --enable-sdl2 --enable-oss`, no kms/udev/alsa.
  GL context "fbdev_vivante", OSS audio patched for `/dev/sound` (fixed S16_LE, no DSP_RESET on pause).
  GCC 14 needs `#include <EGL/eglvivante.h>` in `gfx/drivers_context/vivante_fbdev_ctx.c` and a `(void *)` cast for
  `egl_create_surface` (EGLNativeWindowType is an integer in the Vivante FB shim).
  Requires glibc >= 2.43 (this rootfs). Pad autoconfig: `/vendor2/ngm/ra/autoconfig/sdl2/atc260x-adckeypad.cfg`.
- **LWX/SWX shim** (`/opt/fdata/ngm` notes in MEMORY.md): built here as `fsoverlay/usr/lib/lwxshim.so`;
  `ngm-enter` LD_PRELOADs it. Cores built with `-mdsp` SIGILL on unaligned `lwx` on the 3.0.8 kernel.

## Device-side boot
`/vendor2/boot-usb.sh` (backup `boot-usb.sh.ngmfront`) installs `/vendor2/frontend/retroarch_stub.sh` as dmenu's MinArcade
(`echo ngmfront > /vendor2/frontend.select` to revert). Logs: `/vendor2/ngm/ra/retroarch.log`.

## Open items
- Package etna-viv / mesa3d-etna / SDL2-vivante into this board; port to Buildroot 2026.05 (glibc 2.43, GCC 14.3).
- vsync (fbdev pan doesn't wait for vblank → menu ~186 FPS); `glReadPixels` on supertiled RT unsupported.
- Audio: no /dev/dsp on this firmware boot. See `board/actions/atm7039/rg35xx/patches/retroarch/0002-add-actions-oss-support.patch`
  in the old tree (`/opt/fdata/knulli/knulli-linux`) — likely the right model for this Actions SoC.
- Cores (FBNeo for NeoGeo; gpsp/fceumm for a quick test). Larger GPU pool for real games.
