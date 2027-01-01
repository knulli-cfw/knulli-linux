#!/usr/bin/env python3
"""Shared host store for boards of the same tuple (docker builds).

Store layout, <hosts>/<key>/:
  host/     BR2_HOST_DIR of every member tree; host/<tuple>/sysroot is only a
            mountpoint, each tree's own <tree>/sysroot is bind-mounted over it
  build/    host-* build dirs; member trees link build/host-* here
  configs/  BR2_PACKAGE_HOST_* lines of each member tree (option guard)

The toolchain is built at the tuple's baseline; external.mk rebuilds the
board's own toolchain-wrapper on every run (copy in <tree>/toolchain-wrapper).
A tree is marked by <tree>/.knulli-host (KNULLI_HOST_*, read by external.mk).
See docs/host-share.md.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys

MARKER = ".knulli-host"

KEY_RE = re.compile(
    r"^BR2_("
    r"aarch64|aarch64_be|arm|armeb|mips|mipsel|mips64|mips64el|riscv|x86_64|i386"
    r"|ARCH|ENDIAN|NORMALIZED_ARCH|cortex_\w+|ARM_\w+|AARCH64_\w+|MIPS_\w+|BINFMT_\w+"
    r"|GCC_\w+|BINUTILS_\w+|GLIBC_\w+|TOOLCHAIN_\w+|KERNEL_HEADERS_\w+"
    r"|PACKAGE_HOST_LINUX_HEADERS_\w+|PACKAGE_LINUX_HEADERS|TARGET_OPTIMIZATION"
    r"|SSP_\w+|RELRO_\w+|PIC_PIE|FORTIFY_SOURCE_\w+|CCACHE\w*|REPRODUCIBLE"
    r"|ENABLE_LTO|EXTRA_GCC_CONFIG_OPTIONS|OPTIMIZE_\w+|SHARED_\w+|STATIC_\w+"
    r"|TIME_BITS_64|USE_MMU"
    r")=")
# per board: wrapper flags, sysroot headers, additive host packages
KEY_SKIP_RE = re.compile(
    r"^BR2_(TARGET_OPTIMIZATION|KERNEL_HEADERS_\w+|PACKAGE_HOST_LINUX_HEADERS_\w+"
    r"|PACKAGE_LINUX_HEADERS|TOOLCHAIN_HEADERS_\w+|TOOLCHAIN_OPTIONAL_\w+)=")
# gcc --with-arch for arches whose toolchain is shared across CPUs
BASELINE = {"aarch64": "armv8-a"}
# wrapper cpu flags of the shared target build (external.mk, knulli-target-share.py)
CPU_BASE = {"aarch64": "-mcpu=cortex-a53 -mtune=cortex-a53"}
CPU_RE = re.compile(r"^BR2_(cortex_\w+|ARM_\w+|AARCH64_\w+|GCC_TARGET_(CPU|ARCH|TUNE)|ARCH_NEEDS_\w+)=")
HOST_RE = re.compile(r"^(BR2_PACKAGE_HOST_[A-Z0-9_]+)=(.*)$")


def die(msg):
    sys.stderr.write("host-share: %s\n" % msg)
    sys.exit(1)


def read_config(path):
    if not os.path.isfile(path):
        die("%s not found -- configure the board first" % path)
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def cfg_value(lines, sym):
    for l in lines:
        if l.startswith(sym + "="):
            return l.split("=", 1)[1].strip('"')
    return ""


def variant(lines):
    """(key, tuple, gcc baseline arch or "") of a .config."""
    arch = cfg_value(lines, "BR2_ARCH")
    base = BASELINE.get(arch, "")
    keep = [l for l in lines if KEY_RE.match(l) and not KEY_SKIP_RE.match(l)
            and not (base and CPU_RE.match(l))]
    if "BR2_TOOLCHAIN_BUILDROOT=y" not in lines:
        die("only buildroot-built toolchains can share a host")
    if "BR2_TOOLCHAIN_USES_GLIBC=y" not in lines:
        die("only glibc toolchains can share a host")
    digest = hashlib.sha256("\n".join(sorted(set(keep)) + [base]).encode()).hexdigest()[:12]

    vendor = cfg_value(lines, "BR2_TOOLCHAIN_BUILDROOT_VENDOR") or "buildroot"
    abi = ""
    if "BR2_arm=y" in lines or "BR2_armeb=y" in lines:
        abi = "eabi"
        if "BR2_ARM_EABIHF=y" in lines:
            abi += "hf"
        if "BR2_BINFMT_FDPIC=y" in lines:
            die("FDPIC tuples are not supported")
    elif not re.match(r"^(aarch64|aarch64_be|mips|mipsel)$", arch):
        die("tuple for arch %s not implemented" % arch)
    tup = "%s-%s-linux-gnu%s" % (arch, vendor, abi)
    return "%s-%s" % (tup, digest), tup, base


def read_marker(tree):
    path = os.path.join(tree, MARKER)
    if not os.path.isfile(path):
        return None
    m = {}
    with open(path) as f:
        for l in f:
            if "=" in l:
                k, v = l.rstrip("\n").split("=", 1)
                m[k[len("KNULLI_HOST_"):] if k.startswith("KNULLI_HOST_") else k] = v
    return m


def tree_id(tree, hosts):
    rel = os.path.relpath(os.path.realpath(tree), os.path.realpath(os.path.dirname(hosts)))
    return rel.replace(os.sep, "_")


def host_lines(lines):
    return {m.group(1): m.group(2) for m in map(HOST_RE.match, lines) if m}


def option_conflicts(mine, other):
    """Options of host packages enabled in both configs whose values differ."""
    enabled = {s for s, v in mine.items() if v == "y"} & {s for s, v in other.items() if v == "y"}
    out = []
    for sym in sorted(set(mine) | set(other)):
        parents = [p for p in enabled if sym.startswith(p + "_")]
        # an option belongs to its longest enabled parent; skip packages in their own right
        if not parents or sym in enabled:
            continue
        if mine.get(sym) != other.get(sym):
            out.append("%s: %s vs %s" % (sym, mine.get(sym, "unset"), other.get(sym, "unset")))
    return out


def fresh(tree):
    b = os.path.join(tree, "build")
    if not os.path.isdir(b):
        return True
    return not [d for d in os.listdir(b) if d != "buildroot-config"]


def store_dirs(store, tup):
    return {
        "host": os.path.join(store, "host"),
        "build": os.path.join(store, "build"),
        "configs": os.path.join(store, "configs"),
        "mount": os.path.join(store, "host", tup, "sysroot"),
    }


def collect(tree, store):
    """Move built host-* dirs into the store, then link every store entry."""
    bdir = os.path.join(tree, "build")
    sbuild = os.path.join(store, "build")
    os.makedirs(bdir, exist_ok=True)
    moved = linked = 0
    for d in sorted(os.listdir(bdir)):
        p = os.path.join(bdir, d)
        if not d.startswith("host-") or os.path.islink(p) or not os.path.isdir(p):
            continue
        if not os.path.exists(os.path.join(p, ".stamp_host_installed")):
            continue
        dst = os.path.join(sbuild, d)
        if os.path.islink(dst):
            os.unlink(dst)
        elif os.path.isdir(dst):
            shutil.rmtree(dst)
        os.rename(p, dst)
        os.symlink(dst, p)
        moved += 1
    for d in sorted(os.listdir(sbuild)):
        p = os.path.join(bdir, d)
        if not os.path.lexists(p):
            os.symlink(os.path.join(sbuild, d), p)
            linked += 1
    if moved or linked:
        sys.stderr.write("host-share: %s: %d host dir(s) moved to the store, %d linked\n"
                         % (os.path.basename(tree), moved, linked))


def cmd_check(a):
    if read_marker(a.tree):
        why = "DIRECT_BUILD" if a.direct else "a board not in SHARED_HOST_BOARDS"
        die("%s was built against the shared host store; it cannot be built as %s.\n"
            "  Add the board back to SHARED_HOST_BOARDS, or move the tree away and rebuild."
            % (a.tree, why))


def cmd_prepare(a):
    lines = read_config(os.path.join(a.tree, ".config"))
    key, tup, base = variant(lines)
    store = os.path.join(a.hosts, key)
    m = read_marker(a.tree)
    if m is None:
        if not fresh(a.tree):
            die("%s was built without the shared host (paths baked as /<board>).\n"
                "  Move it away and rebuild from scratch to join the store." % a.tree)
    elif m.get("KEY") != key:
        die("%s: toolchain variant changed (%s -> %s); the tree must be rebuilt from scratch."
            % (a.tree, m.get("KEY"), key))

    d = store_dirs(store, tup)
    for p in (d["host"], d["build"], d["configs"], d["mount"], os.path.join(a.tree, "sysroot")):
        os.makedirs(p, exist_ok=True)

    tid = tree_id(a.tree, a.hosts)
    mine = host_lines(lines)
    bad = []
    for fn in sorted(os.listdir(d["configs"])):
        if fn == tid + ".host":
            continue
        other = {}
        with open(os.path.join(d["configs"], fn)) as f:
            other = host_lines(f.read().splitlines())
        bad += ["%s (vs %s)" % (c, fn[:-5]) for c in option_conflicts(mine, other)]
    if bad:
        die("host package options differ from other trees in store %s:\n  %s\n"
            "  Align the board configs; a shared host can hold only one build of each."
            % (key, "\n  ".join(bad)))
    with open(os.path.join(d["configs"], tid + ".host"), "w") as f:
        f.write("".join("%s=%s\n" % kv for kv in sorted(mine.items())))

    with open(os.path.join(a.tree, MARKER), "w") as f:
        f.write("KNULLI_HOST_KEY=%s\nKNULLI_HOST_TUPLE=%s\nKNULLI_HOST_STORE=%s\n" % (key, tup, store))
        if base:
            f.write("KNULLI_HOST_GCC_ARCH=%s\n" % base)
            f.write("KNULLI_HOST_CPU_BASE=%s\n" % CPU_BASE[tup.split("-")[0]])
    collect(a.tree, store)
    print('BR2_HOST_DIR="%s"' % d["host"])


def cmd_collect(a):
    m = read_marker(a.tree)
    if m:
        collect(a.tree, m["STORE"])


def cmd_docker_args(a):
    m = read_marker(a.tree)
    if not m:
        return
    if a.direct:
        die("%s uses the shared host store, which needs the docker build" % a.tree)
    store = m["STORE"]
    d = store_dirs(store, m["TUPLE"])
    sysroot = os.path.join(a.tree, "sysroot")
    for p in (d["mount"], sysroot):
        os.makedirs(p, exist_ok=True)
    hosts = os.path.dirname(store)
    args = "-v %s:%s -v %s:%s" % (hosts, hosts, sysroot, d["mount"])
    if a.consumer:
        # non-buildroot users of the board toolchain get its own wrapper
        wrapper = os.path.join(a.tree, "toolchain-wrapper")
        if not os.path.isfile(wrapper):
            die("%s has no toolchain-wrapper yet -- build the board first" % a.tree)
        args += " -v %s:%s:ro" % (wrapper, os.path.join(d["host"], "bin", "toolchain-wrapper"))
    print(args)


def cmd_host_dir(a):
    m = read_marker(a.tree)
    print(store_dirs(m["STORE"], m["TUPLE"])["host"] if m else os.path.join(a.tree, "host"))


def cmd_clean(a):
    m = read_marker(a.tree)
    if not m:
        return
    sysroot = os.path.join(a.tree, "sysroot")
    if os.path.isdir(sysroot) and not os.path.islink(sysroot):
        shutil.rmtree(sysroot)
    cfg = os.path.join(m["STORE"], "configs", tree_id(a.tree, os.path.dirname(m["STORE"])) + ".host")
    for p in (cfg, os.path.join(a.tree, "toolchain-wrapper")):
        if os.path.isfile(p):
            os.unlink(p)
    os.unlink(os.path.join(a.tree, MARKER))


def cmd_host_pkgs(a):
    """Host packages of the tree's show-info not installed in its store."""
    m = read_marker(a.tree)
    if not m:
        die("%s is not in the shared host store" % a.tree)
    info = json.load(open(a.info))
    sbuild = os.path.join(m["STORE"], "build")
    miss = sorted(n for n, p in info.items() if p.get("type") == "host" and not p.get("virtual")
                  and not os.path.isfile(os.path.join(sbuild, p["build_dir"].split("/")[1],
                                                      ".stamp_host_installed")))
    if not a.check:
        print(" ".join(miss))
    elif miss:
        die("%s: %d host package(s) not in the store: %s\n"
            "  Run 'make %s-host-build', or pass HOST_MISSING_OK=1 to build them in this tree."
            % (os.path.basename(a.tree), len(miss), " ".join(miss), m["TUPLE"].split("-")[0]))


def cmd_key(a):
    key, tup, base = variant(read_config(a.config))
    print("KEY=%s\nTUPLE=%s\nGCC_ARCH=%s" % (key, tup, base))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("check", cmd_check), ("prepare", cmd_prepare), ("collect", cmd_collect),
                     ("docker-args", cmd_docker_args), ("clean", cmd_clean),
                     ("host-dir", cmd_host_dir)):
        p = sub.add_parser(name)
        p.add_argument("--tree", required=True)
        p.add_argument("--hosts")
        p.add_argument("--direct", action="store_true")
        p.add_argument("--consumer", action="store_true")
        p.set_defaults(fn=fn)
    p = sub.add_parser("host-pkgs")
    p.add_argument("--tree", required=True)
    p.add_argument("--info", required=True)
    p.add_argument("--check", action="store_true")
    p.set_defaults(fn=cmd_host_pkgs)
    p = sub.add_parser("key")
    p.add_argument("--config", required=True)
    p.set_defaults(fn=cmd_key)
    a = ap.parse_args()
    if a.cmd == "prepare" and not a.hosts:
        die("prepare needs --hosts")
    a.fn(a)


if __name__ == "__main__":
    main()
