#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
# From https://github.com/Darrel-954/rocknix-h700-mali (patches/0001, scripts/patch-libmali-noafbc.py).
# The no-AFBC fault and getting Rockchip's G31 blob onto the H700 at all
# were documented by Knifethrower/h700-mali-wayland, on the same blob
# and kernel driver (a shim library in front of the blob there; this
# project patches the blob itself, which also covers Vulkan and 32-bit).
"""
Disable AFBC in the Rockchip libmali bifrost-g31 g29p1 blob for SoCs whose
Mali-G31 is configured without AFBC (Allwinner H616/H700: GPU register
AFBC_FEATURES = 0x00010001). The blob assumes every G31 supports AFBC and
places render targets in AFBC layout, which makes fragment jobs fault with
DATA_INVALID_FAULT.

Each patch entry is (file offset, expected original words, replacement words).
The script refuses to modify anything unless the input matches the known blob
exactly, so a libmali version bump fails the build loudly instead of silently
producing a broken library.

usage: patch-libmali-noafbc.py <libmali.so>   (patched in place)
"""
import hashlib
import struct
import sys

MOV_W0_0 = 0x52800000
RET = 0xD65F03C0

# per blob sha256: (file offset, expected original words, replacement words)
PATCHES = {
    # aarch64
    "9a931238bf5dd65d58e30bc92d6ab4e8417f858b5778dc2fb7fb6430dc7d3b83": [
        # Per-format "AFBC supported" switch (HAL): used by Vulkan image creation.
        # Make it always return false.
        (0x19BB8C0, (0x12003C01, 0x7100D83F), (MOV_W0_0, RET)),
        # GLES/EGL surface format-word builder: its 6th argument (w5) requests
        # AFBC layout (callers pass width > 15 && height > 15). Force it to 0, the
        # same path the driver already takes for small surfaces.
        # "and w5, w5, #0xff" -> "mov w5, #0"
        (0x425FE4, (0x12001CA5,), (0x52800005,)),
        # Default of the WAYLAND_AFBC config option (Wayland window buffers):
        # true -> false. "strb w0, [x8, #8]" -> "strb wzr, [x8, #8]"
        (0x1C70C68, (0x39002100,), (0x3900211F,)),
    ],
    # armhf (Thumb-2): the same two GLES sites
    "82e89b347b59c75005d3b206367564032eb50c0386f3963dee09ba09a31ae289": [
        # AFBC-supported switch: "cmp r0, #0x36; bls" -> "movs r0, #0; bx lr"
        (0x1249BA0, (0xD90C2836,), (0x47702000,)),
        # surface builder AFBC request (7th arg): "ldrb.w r5, [sp, #88]" -> "movs r5, #0; nop"
        (0x238E86, (0x5058F89D,), (0xBF002500,)),
    ],
}


def main():
    path = sys.argv[1]
    data = bytearray(open(path, "rb").read())
    digest = hashlib.sha256(data).hexdigest()
    if digest not in PATCHES:
        sys.exit(f"{path}: unexpected sha256 {digest}; refusing to patch")
    patches = PATCHES[digest]
    for off, orig, new in patches:
        cur = struct.unpack_from(f"<{len(orig)}I", data, off)
        if cur != orig:
            sys.exit(f"{path}: unexpected code at {off:#x}: {[hex(w) for w in cur]}")
        struct.pack_into(f"<{len(new)}I", data, off, *new)
    open(path, "wb").write(data)
    print(f"{path}: applied {len(patches)} AFBC patch(es)")


if __name__ == "__main__":
    main()
