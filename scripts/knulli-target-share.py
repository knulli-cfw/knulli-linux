#!/usr/bin/env python3
"""Shared target build dirs for boards in one host store (docs/host-share.md).

A package's fingerprint is what buildroot would run for it: its expanded
variables and hook macros (make printvars), the patches in the board's global
patch dirs, the global toolchain/flags lines of .config, and the fingerprints
of its dependencies.  linux-headers counts only uapi-touching kernel patches.
Patches in package dirs and LOCAL_SOURCES are not in it: PATCHES in the entry
records them, and an entry made with others is rebuilt and replaced.  OWN_FILES
does the same for everything else in the package's own dir.

Store: <store>/target/<build dir>@<fp>/ holds the finished build dir plus
INSTALLED, a tar of what its install steps added to sysroot/, target/ and
images/, taken right after each step, before finalize and post-build scripts
change the tree; restore order lets a later writer win.  Restore hardlinks
(cp -al) the dir into the tree with all its stamps and unpacks INSTALLED, so
buildroot runs nothing for it.
Stored files are read-only, so an in-place write fails instead of changing
other boards' copies; the kernel, its modules and U-Boot stay out of the store.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
DOCKER_REPO = "/build"
STATE = ".knulli-target"
LOCAL = ".knulli-local"
DROPS = ("libretro-super", "knulli-emulators-drop", "knulli-armhf-drop")
# v4: what its install steps added, tarred at install time (external.mk knulli_step_snap)
INSTALLED = ".knulli-installed.v4.tar"
# hash of the package-dir patches (own and dependencies') an entry was built with
PATCHES = ".knulli-patches"
# hash of the other files in its package dir an entry was built with
OWN_FILES = ".knulli-files"
# package subdirs copied whole into the build
LOCAL_SOURCES = {"knulli-configgen": ("configgen", "data", "evmapy")}
# files-list suffix -> tree subdir
LISTS = ((".files-list-staging.txt", "sysroot"), (".files-list.txt", "target"),
         (".files-list-images.txt", "images"))
GLOBAL_RE = re.compile(
    r"^BR2_(ARCH|ENDIAN|TARGET_OPTIMIZATION|GCC_TARGET_\w+|cortex_\w+|ARM_\w+|AARCH64_\w+"
    r"|SSP_\w+|RELRO_\w+|FORTIFY_SOURCE_\w+|PIC_PIE|OPTIMIZE_\w+|ENABLE_DEBUG|DEBUG_\w+"
    r"|STRIP_\w+|SHARED_\w+|STATIC_\w+|ENABLE_LTO|ENABLE_RUNTIME_DEBUG|TIME_BITS_64"
    r"|TOOLCHAIN_\w+|GLIBC_\w+|BINUTILS_\w+|ROOTFS_MERGED_USR|INIT_\w+)=")
# replaced by the baseline (KNULLI_HOST_CPU_BASE) except for the tune list
CPU_RE = re.compile(r"^BR2_(cortex_\w+|ARM_\w+|AARCH64_\w+|GCC_TARGET_\w+|TARGET_OPTIMIZATION)=")
CPU_FLAG_RE = re.compile(r"^-m(cpu|tune|arch)=")
TUNE_LIST = os.path.join(REPO, "configs", "knulli-cpu-tune.list")
# headers depend on the source and its uapi patches, not on how it was picked
LH_KEEP = {"LINUX_HEADERS_SITE", "LINUX_HEADERS_SITE_METHOD", "LINUX_HEADERS_VERSION",
           "LINUX_HEADERS_SOURCE"}
UAPI_RE = re.compile(rb"^\+\+\+ b/(include/uapi|arch/[^/]+/include/uapi|scripts/headers_install"
                     rb"|scripts/unifdef)", re.M)
SKIP_VAR_RE = re.compile(r"(RDEPENDENCIES|RECURSIVE_DEPENDENCIES|_HASH_FILES$|TOOLCHAIN_WRAPPER_ARGS$)")
LH_SKIP = {"LINUX_HEADERS_PATCHES", "LINUX_HEADERS_PATCH", "LINUX_HEADERS_APPLY_LOCAL_PATCHES"}


def load_stale():
    """knulli-stale.py as a module: both scripts must agree on a package's own files."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "knulli_stale", os.path.join(REPO, "scripts", "knulli-stale.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def die(msg):
    sys.stderr.write("target-share: %s\n" % msg)
    sys.exit(1)


def log(msg):
    sys.stderr.write("target-share: %s\n" % msg)


def parse_vars(path):
    """printvars QUOTED_VARS=YES output -> {name: value}."""
    out, cur, buf = {}, None, []
    rx = re.compile(r"^([A-Za-z0-9_.\-]+)='(.*)$")
    with open(path, errors="replace") as f:
        for line in f:
            m = rx.match(line)
            if m and (cur is None or "".join(buf).endswith("'\n")):
                if cur:
                    out[cur] = "".join(buf)
                cur, buf = m.group(1), [m.group(2) + "\n"]
            else:
                buf.append(line)
    if cur:
        out[cur] = "".join(buf)
    return out


def parse_info(path):
    text = open(path, errors="replace").read()
    return json.JSONDecoder().raw_decode(text[text.index("{"):])[0]


def read_config(tree):
    with open(os.path.join(tree, ".config"), errors="replace") as f:
        return f.read().splitlines()


def cfg_value(lines, sym):
    for l in lines:
        if l.startswith(sym + "="):
            return l.split("=", 1)[1].strip('"').replace("$(BR2_EXTERNAL_KNULLI_PATH)", REPO)
    return ""


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def repo_path(p):
    """Host path of a patch; buildroot names its own relative to its top dir."""
    if p.startswith(DOCKER_REPO + "/"):
        return REPO + p[len(DOCKER_REPO):]
    return p if p.startswith("/") else os.path.join(REPO, "buildroot", p)


def local_sources(name, pkg_dir):
    """(files, dirs) of the package's LOCAL_SOURCES, without Python caches."""
    files, dirs = [], []
    for sub in LOCAL_SOURCES.get(name, ()):
        for dp, dn, fn in os.walk(os.path.join(pkg_dir, sub)):
            dn[:] = [d for d in dn if d != "__pycache__"]
            dirs.append(dp)
            files += [os.path.join(dp, f) for f in fn if not f.endswith(".pyc")]
    return sorted(f for f in files if os.path.isfile(f)), dirs


class Paths:
    """Replace repo paths in expanded values by content (files) or relpath."""

    def __init__(self):
        self.cache = {}
        self.rx = re.compile(r"(?:%s|%s)/[^\s'\"]*" % (re.escape(REPO), re.escape(DOCKER_REPO)))

    def token(self, t):
        if t in self.cache:
            return self.cache[t]
        p = REPO + t[len(DOCKER_REPO):] if t.startswith(DOCKER_REPO + "/") else t
        rel = os.path.relpath(p, REPO)
        if rel.startswith(("output/", "dl/")) or rel.startswith(".."):
            r = rel
        elif os.path.isfile(p):
            r = rel + "#" + (sha(open(p, "rb").read())[:16] if os.path.getsize(p) < (1 << 20)
                             else str(os.path.getsize(p)))
        elif os.path.isdir(p) and "/patches" in "/" + rel:
            r = rel + "#" + self.tree_hash(p)
        elif os.path.isdir(p):
            r = rel
        else:
            r = ""
        self.cache[t] = r
        return r

    def tree_hash(self, d):
        h = hashlib.sha256()
        for dp, dn, fn in os.walk(d):
            dn.sort()
            for f in sorted(fn):
                fp = os.path.join(dp, f)
                if os.path.isfile(fp):
                    h.update(os.path.relpath(fp, d).encode())
                    h.update(open(fp, "rb").read())
        return h.hexdigest()[:16]

    def norm(self, v):
        return self.rx.sub(lambda m: self.token(m.group(0)), v)


def upper(n):
    return n.upper().replace("-", "_").replace(".", "_")


def fingerprints(tree, vars_path, info_path):
    V = parse_vars(vars_path)
    G = parse_info(info_path)
    cfg = read_config(tree)
    P = Paths()
    glines = sorted(l for l in cfg if GLOBAL_RE.match(l))
    glob_tuned = sha("\n".join(glines))
    base = marker(tree).get("KNULLI_HOST_CPU_BASE", "")
    if base:
        opt = [t for t in cfg_value(cfg, "BR2_TARGET_OPTIMIZATION").split() if not CPU_FLAG_RE.match(t)]
        glob_key = sha("\n".join([l for l in glines if not CPU_RE.match(l)]
                                 + ["OPT=" + " ".join(opt + base.split())]))
    else:
        glob_key = glob_tuned
    tune = set(re.sub(r"#.*", "", open(TUNE_LIST).read()).split()) | {"linux"}
    gpd = cfg_value(cfg, "BR2_GLOBAL_PATCH_DIR").split()
    kpatch = cfg_value(cfg, "BR2_LINUX_KERNEL_PATCH").split() \
        if "BR2_KERNEL_HEADERS_AS_KERNEL=y" in cfg else []

    names = sorted((upper(k) for k in G), key=len, reverse=True)
    owned = {}
    for v in V:
        for n in names:
            if v.startswith(n + "_"):
                owned.setdefault(n, []).append(v)
                break

    def uapi():
        h = hashlib.sha256()
        for d in kpatch:
            if os.path.isdir(d):
                for f in sorted(os.listdir(d)):
                    c = open(os.path.join(d, f), "rb").read()
                    if UAPI_RE.search(c):
                        h.update(c)
        return "uapi#" + h.hexdigest()

    own, own_tuned = {}, {}
    for k, info in G.items():
        lh = k == "linux-headers"
        if info.get("type") == "host":
            # one build per host store (knulli-host-share.py guards the options)
            own[k] = sha("host\n%s\n%s" % (k, info.get("version", "")))
            continue
        parts = [glob_key]
        raw = info.get("name") or k
        parts += [P.token(os.path.join(d, raw)) for d in gpd]
        if lh:
            parts.append(uapi())
        for v in sorted(owned.get(upper(k), [])):
            if SKIP_VAR_RE.search(v) or (lh and v not in LH_KEEP) \
                    or (v.startswith("TOOLCHAIN_EXTERNAL_") and "toolchain-external" not in G):
                continue
            if v.endswith("_HOOKS"):
                for macro in V[v].split():
                    macro = macro.strip("'")
                    if lh and macro in LH_SKIP:
                        continue
                    parts.append(macro + "=" + P.norm(V.get(macro, "")))
            parts.append(v + "=" + P.norm(V[v]))
        own[k] = sha("\n".join(parts))
        if glob_key != glob_tuned and (k in tune or k.startswith("uboot")):
            own_tuned[k] = sha("\n".join([glob_tuned] + parts[1:]))

    memo = {}

    def fp(k):
        if k not in memo:
            memo[k] = "loop"
            deps = sorted(fp(d) for d in G[k].get("dependencies", []) if d in G)
            memo[k] = sha(own[k] + "".join(deps))[:16]
        return memo[k]

    def fp_actual(k):
        # dependents see a tuned package by its cpu-neutral fingerprint: same ABI
        if k not in own_tuned:
            return fp(k)
        deps = sorted(fp(d) for d in G[k].get("dependencies", []) if d in G)
        return sha(own_tuned[k] + "".join(deps))[:16]

    kmemo = {}

    def board_only(k):
        if k not in kmemo:
            kmemo[k] = False
            # drops copy in payloads their recipe does not name
            kmemo[k] = k == "linux" or k.startswith("uboot") or k in DROPS or any(
                board_only(d) for d in G[k].get("dependencies", []) if d in G)
        return kmemo[k]

    order = {}

    def topo(k):
        if k not in order:
            order[k] = -1
            for d in G[k].get("dependencies", []):
                if d in G:
                    topo(d)
            order[k] = len(order)
    for k in sorted(G):
        topo(k)

    pmemo = {}

    def own_patches(k):
        if k == "linux-headers" or G[k].get("type") == "host":
            return []
        files = [repo_path(p) for p in G[k].get("patches") or [] if "://" not in p]
        return sorted(f for f in files if os.path.isfile(f)
                      and not any(f.startswith(d.rstrip("/") + "/") for d in gpd))

    def patches(k):
        """(hash, newest own mtime, newest dependency mtime, own patches)"""
        if k not in pmemo:
            pmemo[k] = ("loop", 0, 0, [])
            files = own_patches(k)
            srcs, sdirs = local_sources(k, repo_path(G[k].get("package_dir") or ""))
            deps = [patches(d) for d in G[k].get("dependencies", [])
                    if d in G and G[d].get("type") != "host"]
            h = sha("\n".join([os.path.relpath(f, REPO) + "#" + sha(open(f, "rb").read()) for f in files + srcs]
                              + sorted(d[0] for d in deps)))[:16]
            pmemo[k] = (h, max([os.stat(f).st_mtime for f in files + srcs + sdirs], default=0),
                        max([max(d[1], d[2]) for d in deps], default=0),
                        [os.path.relpath(f, REPO) for f in files])
        return pmemo[k]

    stale = load_stale()

    def own_files(k):
        """[hash, newest mtime] of the package dir's other files"""
        d = repo_path(G[k].get("package_dir") or "")
        if G[k].get("type") != "target" or G[k].get("virtual") or not os.path.isdir(d):
            return ["", 0]
        files = stale.own_files(d)
        return [stale.hash_tree(files, d), max([os.lstat(f).st_mtime for f in files], default=0)]

    return {k: {"patches": patches(k), "files": own_files(k), "fp": fp_actual(k), "nfp": fp(k), "dir": os.path.basename(G[k].get("stamp_dir") or ""),
                "type": G[k].get("type"), "virtual": bool(G[k].get("virtual")),
                "board": board_only(k), "order": order[k]} for k in G}


def marker(tree):
    m = {}
    path = os.path.join(tree, ".knulli-host")
    if os.path.isfile(path):
        for l in open(path):
            if "=" in l:
                k, v = l.rstrip("\n").split("=", 1)
                m[k] = v
    return m


def store_of(tree):
    return os.path.join(marker(tree)["KNULLI_HOST_STORE"], "target")


def shareable(p):
    return p["type"] == "target" and not p["virtual"] and p["dir"] and not p.get("board")


def read_only(d):
    for dp, dn, fn in os.walk(d):
        for f in fn:
            fp = os.path.join(dp, f)
            if not os.path.islink(fp):
                st = os.lstat(fp)
                if st.st_mode & 0o222:
                    os.chmod(fp, st.st_mode & ~0o222)


def listed(d):
    """Tree-relative paths a finished build dir's files lists name."""
    out = []
    for name, sub in LISTS:
        path = os.path.join(d, name)
        if os.path.isfile(path):
            for l in open(path, errors="replace"):
                if "," in l:
                    out.append(os.path.normpath(os.path.join(sub, l.rstrip("\n").split(",", 1)[1])))
    return out


def owners(bdir):
    """Path -> build dir of the package that wrote it last."""
    dirs = []
    for e in os.listdir(bdir):
        st = os.path.join(bdir, e, ".stamp_installed")
        if os.path.isfile(st):
            dirs.append((os.stat(st).st_mtime, e))
    own = {}
    for _, e in sorted(dirs):
        for f in listed(os.path.join(bdir, e)):
            own[f] = e
    return own


def clobbered(tree, own):
    """Warn where a package built here overwrote files of a restored one."""
    path = os.path.join(tree, STATE, "restored.txt")
    if not os.path.isfile(path):
        return
    restored = set(open(path).read().split())
    hits = {}
    for e in restored:
        d = os.path.join(tree, "build", e)
        if os.path.isdir(d):
            for f in listed(d):
                w = own.get(f)
                if w and w != e and w not in restored:
                    hits.setdefault((e, w), []).append(f)
    for (e, w), fs in sorted(hits.items()):
        log("WARNING: %s overwrote %d file(s) of restored %s, e.g. %s" % (w, len(fs), e, fs[0]))


SNAP = ".knulli-snap.v4"


def pack(d, out):
    """Merge the per-step tars external.mk's knulli_step_snap wrote at install time."""
    if os.path.lexists(out):
        os.unlink(out)  # a restored dir's own, hard-linked to the store
    subprocess.check_call(["tar", "-cf", out, "-T", "/dev/null"])
    for sub in ("sysroot", "images", "target"):
        t = os.path.join(d, ".knulli-inst-%s.tar" % sub)
        if os.path.isfile(t):
            subprocess.check_call(["tar", "-Af", out, t])


def linked_from(dst, src):
    a, b = os.path.join(dst, ".stamp_built"), os.path.join(src, ".stamp_built")
    return os.path.isfile(a) and os.path.isfile(b) and os.stat(a).st_ino == os.stat(b).st_ino


def cmd_fingerprint(a):
    fps = fingerprints(a.tree, a.vars, a.info)
    os.makedirs(os.path.join(a.tree, STATE), exist_ok=True)
    with open(os.path.join(a.tree, STATE, "fp.json"), "w") as f:
        json.dump(fps, f, indent=1, sort_keys=True)


def load_fps(tree):
    path = os.path.join(tree, STATE, "fp.json")
    if not os.path.isfile(path):
        die("%s missing -- run fingerprint first" % path)
    return json.load(open(path))


def mtime(path):
    return os.stat(path).st_mtime if os.path.exists(path) else 0


def patches_current(d, p):
    """Whether build dir d was made with the package-dir patches of today."""
    if "patches" not in p:
        return True  # fp.json of an older script
    want, own_t, dep_t, files = p["patches"]
    rec = os.path.join(d, PATCHES)
    if os.path.isfile(rec):
        return open(rec).read().strip() == want
    # no record: patches older than the steps that used them, none added or removed
    if own_t > mtime(os.path.join(d, ".stamp_patched")) or dep_t > mtime(os.path.join(d, ".stamp_configured")):
        return False
    path = os.path.join(d, ".applied_patches_list")
    applied = [repo_path(l.strip()) for l in open(path)] if os.path.isfile(path) else []
    return set(os.path.join(REPO, f) for f in files) <= set(applied) \
        and all(os.path.isfile(f) for f in applied
                if f.startswith(REPO + "/") and not f.startswith(REPO + "/buildroot/dl/"))


def files_current(d, p):
    """Whether build dir d was made with the package's own files of today."""
    want, newest = p.get("files") or ("", 0)
    rec = os.path.join(d, OWN_FILES)
    if os.path.isfile(rec):
        return open(rec).read().strip() == want
    return newest <= mtime(os.path.join(d, ".stamp_built"))


def has_target_files(d):
    """False for a dir whose snapshot missed the files install-target added."""
    listing, tar = os.path.join(d, ".files-list.txt"), os.path.join(d, ".knulli-inst-target.tar")
    if not os.path.isfile(listing) or not os.path.getsize(listing) or not os.path.isfile(tar):
        return True
    with open(tar, "rb") as f:
        return f.read(1) != b"\0"


def usable(entry, p):
    return os.path.isfile(os.path.join(entry, INSTALLED)) and has_target_files(entry) \
        and patches_current(entry, p) and files_current(entry, p)


def record_patches(entry, p):
    for name, key in ((PATCHES, "patches"), (OWN_FILES, "files")):
        rec = os.path.join(entry, name)
        if key in p and not os.path.isfile(rec):
            with open(rec, "w") as f:
                f.write(p[key][0] + "\n")


def cmd_restore(a):
    fps = load_fps(a.tree)
    store = store_of(a.tree)
    bdir = os.path.join(a.tree, "build")
    os.makedirs(bdir, exist_ok=True)
    todo = []
    own = 0
    skipped = []
    for k, p in sorted(fps.items(), key=lambda kv: kv[1].get("order", 0)):
        if not shareable(p):
            continue
        dst = os.path.join(bdir, p["dir"])
        src = os.path.join(store, "%s@%s" % (p["dir"], p["fp"]))
        stored = usable(src, p)
        if os.path.lexists(dst):
            if os.path.exists(os.path.join(dst, ".stamp_installed")) or not linked(dst):
                continue
            # store-linked but not installed: relink, or rebuild (its configure-time
            # file snapshot belongs to another tree, so its file lists would be wrong)
            shutil.rmtree(dst)
            if not stored:
                own += 1
                continue
        elif not stored:
            if os.path.isdir(src):
                skipped.append(p["dir"])
            continue
        record_patches(src, p)
        subprocess.check_call(["cp", "-al", src, dst])
        todo.append(src)
    for src in todo:
        subprocess.check_call(["tar", "-C", a.tree, "--keep-directory-symlink", "-xf",
                               os.path.join(src, INSTALLED)])
    with open(os.path.join(a.tree, STATE, "restored.txt"), "a") as f:
        f.write("".join(os.path.basename(x).rsplit("@", 1)[0] + "\n" for x in todo))
    log("%s: %d package(s) restored from the store, %d unfinished removed to rebuild"
        % (os.path.basename(a.tree), len(todo), own))
    if skipped:
        log("outdated or incomplete in the store, will be rebuilt: " + " ".join(skipped))


def left_outdated(tree):
    """Packages the check before this build left outdated; None if it did not finish."""
    d = os.path.join(tree, ".knulli-stale")
    man, raw = os.path.join(d, "manifest.json"), os.path.join(d, "show-info.raw")
    if not os.path.isfile(man) or mtime(man) < mtime(raw):
        return None
    left = json.load(open(man)).get("left")
    return None if left is None else set(left)


def stored_elsewhere(src, dst):
    """Whether build dir src is in the store under another fingerprint than dst's."""
    f = os.path.join(src, ".stamp_built")
    return os.path.isfile(f) and os.stat(f).st_nlink > 1 and not linked_from(dst, src)


def cmd_collect(a):
    fps = load_fps(a.tree)
    left = left_outdated(a.tree)
    if left is None:
        log("%s: no staleness check for this build, nothing added to the store"
            % os.path.basename(a.tree))
        return
    store = store_of(a.tree)
    os.makedirs(store, exist_ok=True)
    bdir = os.path.join(a.tree, "build")
    own = owners(bdir)
    clobbered(a.tree, own)
    n = 0
    for k, p in sorted(fps.items()):
        if not shareable(p):
            continue
        src = os.path.join(bdir, p["dir"])
        dst = os.path.join(store, "%s@%s" % (p["dir"], p["fp"]))
        if os.path.islink(src) or not os.path.isfile(os.path.join(src, ".stamp_installed")) \
                or os.path.exists(os.path.join(src, LOCAL)) \
                or not os.path.exists(os.path.join(src, SNAP)) \
                or usable(dst, p) or not has_target_files(src) or not patches_current(src, p) \
                or not files_current(src, p) \
                or k in left or stored_elsewhere(src, dst):
            continue  # also skips packages configured before install steps were snapshotted
        tmp = dst + ".tmp"
        if os.path.isdir(tmp):
            shutil.rmtree(tmp)
        subprocess.check_call(["cp", "-al", src, tmp])
        pack(src, os.path.join(tmp, INSTALLED))
        record_patches(tmp, p)
        read_only(tmp)
        if os.path.isdir(dst):
            # older INSTALLED format, other patches or no target files
            shutil.rmtree(dst)
        os.rename(tmp, dst)
        n += 1
    log("%s: %d package(s) added to the store" % (os.path.basename(a.tree), n))


def cmd_unshare(a):
    """Give PKG's build dir its own inodes before an in-place rebuild."""
    fps = load_fps(a.tree) if os.path.isfile(os.path.join(a.tree, STATE, "fp.json")) else {}
    p = fps.get(a.pkg)
    if not p or not p["dir"]:
        return
    d = os.path.join(a.tree, "build", p["dir"])
    if not os.path.isdir(d) or os.path.islink(d):
        return
    if p.get("board") or os.path.exists(os.path.join(d, LOCAL)):
        return
    if linked(d):
        make_own(d)
    # in-place rebuilds may carry local edits: never collected
    open(os.path.join(d, LOCAL), "w").close()


def make_own(d):
    tmp = d + ".unshare"
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    subprocess.check_call(["cp", "-a", d, tmp])
    subprocess.check_call(["chmod", "-R", "u+w", tmp])
    shutil.rmtree(d)
    os.rename(tmp, d)


def linked(d):
    for dp, dn, fn in os.walk(d):
        for f in fn:
            st = os.lstat(os.path.join(dp, f))
            if st.st_nlink > 1 and not os.path.islink(os.path.join(dp, f)):
                return True
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fingerprint")
    p.add_argument("--tree", required=True)
    p.add_argument("--vars", required=True)
    p.add_argument("--info", required=True)
    p.set_defaults(fn=cmd_fingerprint)
    for name, fn in (("restore", cmd_restore), ("collect", cmd_collect)):
        p = sub.add_parser(name)
        p.add_argument("--tree", required=True)
        p.set_defaults(fn=fn)
    p = sub.add_parser("unshare")
    p.add_argument("--tree", required=True)
    p.add_argument("--pkg", required=True)
    p.set_defaults(fn=cmd_unshare)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
