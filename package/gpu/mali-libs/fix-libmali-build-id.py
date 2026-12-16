#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""
Repoint the libmali build-id references at the moved .note.gnu.build-id.

The blobs were run through patchelf, which moved the note into a new segment
but left PT_NOTE and the relative relocation the shader compiler hashes
(cache key: note + 16, length note[1]) at the old address, now covered by the
grown program header table. On the 32-bit blobs that length reads as the next
p_offset and glLinkProgram faults reading past the text segment.

usage: fix-libmali-build-id.py <libmali.so>   (patched in place)
"""
import struct
import sys

PT_LOAD, PT_NOTE = 1, 4
SHT_REL, SHT_RELA = 9, 4
R_RELATIVE = {40: 23, 183: 1027}  # EM_ARM, EM_AARCH64


def main():
    path = sys.argv[1]
    d = bytearray(open(path, "rb").read())
    if d[:4] != b"\x7fELF" or d[5] != 1:
        sys.exit(f"{path}: not a little-endian ELF")
    is64 = d[4] == 2
    if is64:
        machine, = struct.unpack_from("<H", d, 18)
        phoff, shoff = struct.unpack_from("<QQ", d, 32)
        phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<HHHHH", d, 54)
        ph_fmt, sh_fmt, word = "<IIQQQQQQ", "<IIQQQQIIQQ", "<Q"
    else:
        machine, = struct.unpack_from("<H", d, 18)
        phoff, shoff = struct.unpack_from("<II", d, 28)
        phentsize, phnum, shentsize, shnum, shstrndx = struct.unpack_from("<HHHHH", d, 42)
        ph_fmt, sh_fmt, word = "<IIIIIIII", "<IIIIIIIIII", "<I"
    rel_type = R_RELATIVE[machine]

    phdrs = []
    for i in range(phnum):
        f = list(struct.unpack_from(ph_fmt, d, phoff + i * phentsize))
        if is64:  # type flags off vaddr paddr filesz memsz align
            p = dict(type=f[0], off=f[2], vaddr=f[3], filesz=f[5])
        else:     # type off vaddr paddr filesz memsz flags align
            p = dict(type=f[0], off=f[1], vaddr=f[2], filesz=f[4])
        p["at"] = phoff + i * phentsize
        phdrs.append(p)

    secs = []
    for i in range(shnum):
        f = struct.unpack_from(sh_fmt, d, shoff + i * shentsize)
        secs.append(dict(name=f[0], type=f[1], addr=f[3], off=f[4], size=f[5], entsize=f[9]))
    strtab = secs[shstrndx]["off"]
    name = lambda s: d[strtab + s["name"]:d.index(b"\0", strtab + s["name"])].decode()
    note = next(s for s in secs if name(s) == ".note.gnu.build-id")
    pnote = next(p for p in phdrs if p["type"] == PT_NOTE)
    old, new = pnote["vaddr"], note["addr"]
    if old == new:
        print(f"{path}: build-id note in place")
        return

    def file_off(vaddr):
        for p in phdrs:
            if p["type"] == PT_LOAD and p["vaddr"] <= vaddr < p["vaddr"] + p["filesz"]:
                return vaddr - p["vaddr"] + p["off"]
        sys.exit(f"{path}: {vaddr:#x} not in a file-backed segment")

    fixed = 0
    wsz = struct.calcsize(word)
    for s in secs:
        if s["type"] not in (SHT_REL, SHT_RELA):
            continue
        for e in range(s["off"], s["off"] + s["size"], s["entsize"]):
            r_offset, r_info = struct.unpack_from(word + word[1], d, e)
            if (r_info & 0xffffffff if is64 else r_info & 0xff) != rel_type:
                continue
            if s["type"] == SHT_RELA:
                at = e + 2 * wsz
            else:
                at = file_off(r_offset)
            if struct.unpack_from(word, d, at)[0] == old:
                struct.pack_into(word, d, at, new)
                fixed += 1

    if is64:
        struct.pack_into("<QQQ", d, pnote["at"] + 8, note["off"], new, new)
    else:
        struct.pack_into("<III", d, pnote["at"] + 4, note["off"], new, new)
    open(path, "wb").write(d)
    print(f"{path}: build-id note {old:#x} -> {new:#x}, {fixed} relocation(s)")


if __name__ == "__main__":
    main()
