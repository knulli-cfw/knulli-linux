#!/usr/bin/env python3
"""
knulli-stale.py -- report packages whose build inputs changed since the last
recorded state, so buildroot can be told to rebuild exactly those (and their
dependents) instead of hand-picking -rebuild/-dirclean lists.

Buildroot stamps are per-package and it does not invalidate dependents when a
library changes, nor does it notice .mk/patch edits in an already-built
package. This tool adds the missing freshness layer *around* buildroot, in our
own tree only (no buildroot/batocera submodule changes):

  inputs of a package =
      its .mk file
      its Config.in
      its patch files   (package dir + BR2_GLOBAL_PATCH_DIR/<pkg>, incl.
                         versioned subdirs, mirroring buildroot's
                         pkg-patches-dirs logic)
      kernel patches    (BR2_LINUX_KERNEL_PATCH dir, for linux* packages)
      its drop payload  (libretro-super / knulli-emulators-drop /
                         knulli-armhf-drop read a prebuilt drop from the
                         repo-root caches; hashed as metadata contents +
                         payload listing -- see hash_drop)
      its .config slice (lines for its own Kconfig symbols)
      its dependency set

State is kept in a manifest (output/<board>/.knulli-stale/manifest.json).
On check, changed inputs mark a package stale; staleness then propagates
transitively through the reverse-dependency graph (from buildroot's own
`show-info` output). The check only reports -- it never removes or
rebuilds anything.  The one destructive mode is the explicit
--clean-orphans: it deletes build directories the package graph no longer
knows about (packages removed from the config, renamed upstream, or
leftovers of interrupted builds) -- nothing reads them and they pile up
to tens of GB on long-lived boards.

Usage:
  knulli-stale.py --repo REPO --board BOARD --output DIR --raw SHOW_INFO.raw
                  [--manifest PATH] [--refresh] [--mtime] [--json] [--all]
                  [--clean-orphans]

  --raw      stdout of `make ... show-info` (the package graph JSON)
  --refresh  record the current state as the new baseline and exit
  --mtime    without a manifest, fall back to an mtime heuristic: inputs
             newer than the package's newest stamp are reported stale
  --json     machine-readable report on stdout
  --all      list every stale/affected package, not just the first 30
  --clean-orphans
             delete build dirs unknown to the package graph and exit;
             the only destructive mode (preview via the normal check)

Exit status: 0 = nothing stale, 1 = stale packages found, 2 = error.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections import defaultdict, deque

MANIFEST_VERSION = 1
MAX_LISTED = 30

# build directories that belong to buildroot/knulli infrastructure rather
# than to the package system -- never reported as orphans
ORPHAN_IGNORE = {"buildroot-config", "buildroot-fs"}
ORPHAN_IGNORE_PREFIXES = ("boot_package-",)

# --------------------------------------------------------------------------
# hashing helpers
# --------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    with open(path, "rb") as f:
        return sha256_bytes(f.read())


def hash_files(paths) -> str:
    """Stable hash over a set of files: contents + names, missing = marker."""
    h = hashlib.sha256()
    for p in sorted(set(paths)):
        try:
            with open(p, "rb") as f:
                data = f.read()
        except OSError:
            data = b""
        h.update(os.path.basename(p).encode())
        h.update(b"\0")
        h.update(sha256_bytes(data).encode())
        h.update(b"\0")
    return h.hexdigest()


# --------------------------------------------------------------------------
# drop payloads (libretro-super, knulli-emulators-drop, knulli-armhf-drop)
# --------------------------------------------------------------------------

# These packages have no source of their own: their payload is a prebuilt
# drop cached by a *-drop target under the repo root (cores-cache/,
# emulators-cache/, armhf-cache/), outside output/ and outside the tracked
# tree -- so neither buildroot's stamps nor the package-dir hash notice a
# drop refresh.  Hash the drop explicitly; the key derivations mirror the
# .mk files exactly.

DROP_DEVICE_DIR = "package/cores/libretro-super/overlay/devices"


def hash_drop(drop_dir: str) -> str:
    """Listing hash over a drop payload: contents of the top-level metadata
    files (drop.info, *.list, PARTIAL, ...) plus the (relpath, size, mtime)
    of every file below.  Payloads are gigabytes (a cores drop is ~1.4G),
    so file contents are never read past the small metadata files; a
    *-drop refresh rewrites the payload, and any rewrite changes sizes or
    mtimes, which is what this catches."""
    try:
        names = sorted(os.listdir(drop_dir))
    except OSError:
        return "MISSING"
    h = hashlib.sha256()
    for fn in names:
        p = os.path.join(drop_dir, fn)
        if os.path.isfile(p):
            h.update(fn.encode())
            h.update(b"\0")
            h.update(sha256_file(p).encode())
            h.update(b"\0")
    for dirpath, _dn, fns in os.walk(drop_dir):
        for fn in sorted(fns):
            p = os.path.join(dirpath, fn)
            try:
                st = os.stat(p)
            except OSError:
                continue
            h.update(os.path.relpath(p, drop_dir).encode())
            h.update(b"\0")
            h.update(str(st.st_size).encode())
            h.update(b"\0")
            h.update(str(int(st.st_mtime)).encode())
            h.update(b"\0")
    return h.hexdigest()


def _config_str(config_text: str, symbol: str) -> str:
    """Value of an active SYMBOL="value" line in the .config text."""
    m = re.search(r'^%s="(.*)"$' % re.escape(symbol), config_text, re.M)
    return m.group(1) if m else ""


def _device_field(device_file: str, field: str) -> str:
    """First 'field value' line of a .device file (the awk the .mk files use)."""
    try:
        with open(device_file) as f:
            for line in f:
                cols = line.split()
                if len(cols) >= 2 and cols[0] == field:
                    return cols[1]
    except OSError:
        pass
    return ""


def resolve_drop_dir(rawname: str, config_text: str, repo: str):
    """The drop directory a drop-consuming package reads on this board, or
    None when it consumes no drop or the board does not configure one."""
    if rawname == "libretro-super":
        device = _config_str(config_text, "BR2_PACKAGE_LIBRETRO_SUPER_DEVICE")
        if not device:
            return None
        profile = _device_field(
            os.path.join(repo, DROP_DEVICE_DIR, device + ".device"), "PROFILE")
        if not profile:
            return None
        return os.path.join(repo, "cores-cache", "drop", profile)

    if rawname == "knulli-emulators-drop":
        device = _config_str(
            config_text, "BR2_PACKAGE_KNULLI_EMULATORS_DROP_DEVICE")
        if not device:
            return None
        devfile = os.path.join(repo, DROP_DEVICE_DIR, device + ".device")
        profile = _device_field(devfile, "PROFILE")
        if not profile:
            return None
        gpu = _device_field(devfile, "GPU")
        # mirrors KNULLI_EMULATORS_DROP_KEY: mali keeps the unsuffixed dir
        key = profile + ("" if gpu in ("", "mali") else "-" + gpu)
        return os.path.join(repo, "emulators-cache", "drop", key)

    if rawname == "knulli-armhf-drop":
        # keyed on the board, not on an ABI profile (see harvest-armhf.sh)
        device = _config_str(config_text, "BR2_PACKAGE_KNULLI_ARMHF_DROP_DEVICE")
        if not device:
            return None
        return os.path.join(repo, "armhf-cache", "drop", device)

    return None


# --------------------------------------------------------------------------
# show-info JSON extraction
# --------------------------------------------------------------------------

def extract_show_info(text: str):
    """Pull the show-info JSON object out of possibly noisy make output.

    clean-json minifies the blob to one line, but $(info)/$(warning) output
    from unrelated makefiles can share stdout, and docker -t injects CRs.
    Try every '{' position, keep the first parse that looks like our graph.
    """
    text = text.replace("\r", "")
    candidates = []
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        depth = 0
        in_str = False
        esc = False
        for j in range(i, len(text)):
            c = text[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    blob = text[i:j + 1]
                    try:
                        obj = json.loads(blob)
                    except ValueError:
                        break
                    if isinstance(obj, dict) and obj and all(
                        isinstance(v, dict) and "stamp_dir" in v for v in obj.values()
                    ):
                        return obj
                    candidates.append(obj)
                    break
    if candidates:
        return candidates[0]
    raise SystemExit("error: no show-info JSON found in raw output -- "
                     "regenerate it with `make <board>-stale`")


# --------------------------------------------------------------------------
# package input resolution
# --------------------------------------------------------------------------

def normalize_pkg_dir(pkg_dir: str, repo: str) -> str:
    """json-info prints package_dir relative to the buildroot cwd, or absolute
    with the build-env path prefix (docker mounts the repo at /build)."""
    if not pkg_dir:
        return ""
    # docker build env: repo is mounted at /build
    if pkg_dir == "/build" or pkg_dir.startswith("/build/"):
        return os.path.join(repo, pkg_dir[len("/build"):].lstrip("/"))
    if os.path.isabs(pkg_dir):
        return pkg_dir
    # relative: either under the repo or under buildroot/ (buildroot cwd)
    for base in (repo, os.path.join(repo, "buildroot")):
        cand = os.path.join(base, pkg_dir)
        if os.path.isdir(cand):
            return cand
    return os.path.join(repo, pkg_dir)


class MkIndex:
    """Fallback index: rawname.mk -> path, for packages whose package_dir
    cannot be resolved (path prefixes from another machine, submodules...)."""

    def __init__(self, repo: str):
        self.by_name = {}
        roots = [
            os.path.join(repo, "package"),
            os.path.join(repo, "buildroot", "package"),
            os.path.join(repo, "batocera", "package"),
        ]
        for root in roots:
            if not os.path.isdir(root):
                continue
            for dirpath, _dirnames, filenames in os.walk(root):
                for fn in filenames:
                    if fn.endswith(".mk"):
                        name = fn[:-3]
                        # first root wins; prefer our tree over submodules
                        self.by_name.setdefault(name, os.path.join(dirpath, fn))

    def find(self, rawname: str) -> str:
        return self.by_name.get(rawname, "")


def patch_files_for(pkg_dir: str, global_patch_dirs, rawname: str, version: str):
    """Patch inputs for a package, mirroring buildroot's pkg-patches-dirs:
    the package dir plus <global>/ <rawname>, with a <version> subdir taking
    precedence when present."""
    dirs = []
    if pkg_dir and os.path.isdir(pkg_dir):
        dirs.append(pkg_dir)
    for g in global_patch_dirs:
        if g:
            d = os.path.join(g, rawname)
            if os.path.isdir(d):
                dirs.append(d)
    files = []
    for d in dirs:
        vd = os.path.join(d, version) if version else ""
        use = vd if (version and os.path.isdir(vd)) else d
        for fn in os.listdir(use):
            if fn.endswith((".patch", ".diff")) or fn.startswith("series"):
                files.append(os.path.join(use, fn))
    return files


def config_slice(config_text: str, rawname: str, is_kernel: bool):
    """Best-effort .config lines that belong to this package's Kconfig
    symbols. Over-matching only causes extra rebuilds, never missed ones
    within the same symbol family."""
    upper = rawname.upper().replace("-", "_")
    pat = re.compile(r"^BR2_PACKAGE_[A-Z0-9_]*" + re.escape(upper) + r"([_=][A-Z0-9_]+)?=")
    kpat = re.compile(r"^BR2_LINUX_KERNEL[A-Z0-9_]*=") if is_kernel else None
    out = []
    for line in config_text.splitlines():
        if pat.match(line) or (kpat and kpat.match(line)):
            out.append(line)
    return out


def expand_external_refs(value: str, repo: str) -> str:
    """.config values may carry literal $(BR2_EXTERNAL_KNULLI_PATH) references
    (knulli's defconfig writer keeps them unexpanded); resolve them here."""
    return value.replace("$(BR2_EXTERNAL_KNULLI_PATH)", repo)


def de_dockerize(path: str, repo: str) -> str:
    """The .config of a docker-built board carries /build/... paths (the repo
    is mounted at /build inside the container). Map them onto this repo."""
    if path == "/build":
        return repo
    if path.startswith("/build/"):
        return os.path.join(repo, path[len("/build/"):])
    return path


def resolve_kernel_patch_dir(value: str, repo: str) -> str:
    """BR2_LINUX_KERNEL_PATCH is an absolute path from the environment that
    generated .config; remap onto this repo when it does not exist."""
    if not value:
        return ""
    if os.path.isdir(value):
        return value
    cand = de_dockerize(value, repo)
    if os.path.isdir(cand):
        return cand
    idx = value.find("/board/")
    if idx >= 0:
        cand = os.path.join(repo, value[idx + 1:])
        if os.path.isdir(cand):
            return cand
    return ""


def package_inputs(key, pkg, cfg, repo, mkindex, config_text):
    """Compute (combined_hash, parts, mk, files) for one package's inputs.

    key is the outer JSON key (e.g. host-openssl); for host packages the
    .mk may live under either the host name or the raw name."""
    rawname = pkg.get("name") or ""
    version = pkg.get("version") or ""
    pkg_dir = normalize_pkg_dir(pkg.get("package_dir", ""), repo)

    mk = ""
    for cand_name in (key, rawname):
        if pkg_dir and cand_name:
            cand = os.path.join(pkg_dir, cand_name + ".mk")
            if os.path.isfile(cand):
                mk = cand
                break
    if not mk:
        mk = mkindex.find(key) or (mkindex.find(rawname) if rawname != key else "")

    cin = os.path.join(pkg_dir, "Config.in") if pkg_dir and os.path.isfile(
        os.path.join(pkg_dir, "Config.in")) else ""

    global_dirs = [d for d in cfg.get("global_patch_dirs", []) if os.path.isdir(d)]
    patches = patch_files_for(pkg_dir, global_dirs, rawname, version)

    # BR2_LINUX_KERNEL_PATCH only feeds the 'linux' package itself; other
    # linux-* packages (linux-pam, linux-headers, kernel-*) have their own
    # patch dirs covered by the package_dir hash.
    is_kernel = rawname == "linux"
    kdir = resolve_kernel_patch_dir(cfg.get("kernel_patch_dir", ""), repo) if is_kernel else ""
    kfiles = []
    if kdir:
        for dirpath, _dn, fns in os.walk(kdir):
            kfiles.extend(os.path.join(dirpath, fn) for fn in fns)

    slice_lines = config_slice(config_text, rawname, is_kernel)

    parts = {
        "mk": sha256_file(mk) if mk and os.path.isfile(mk) else "MISSING",
        "config_in": sha256_file(cin) if cin else "ABSENT",
        "patches": hash_files(patches),
        "kernel_patches": hash_files(kfiles),
        "config": sha256_bytes("\n".join(slice_lines).encode()),
        "deps": sha256_bytes("\n".join(sorted(pkg.get("dependencies", []))).encode()),
    }
    # drop-consuming packages: the drop is a real input, and it lives
    # outside the tracked tree and output/ -- hash it explicitly
    drop_dir = resolve_drop_dir(rawname, config_text, repo)
    if drop_dir is not None:
        parts["drop"] = hash_drop(drop_dir)
    combined = sha256_bytes(json.dumps(parts, sort_keys=True).encode())
    files = ([mk] if mk else []) + ([cin] if cin else []) + patches + kfiles
    return combined, parts, mk, files


# --------------------------------------------------------------------------
# manifest
# --------------------------------------------------------------------------

def stable_config_text(config_text: str) -> str:
    """.config carries lines that change on every commit or environment
    (external version strings, build paths); exclude them so the
    config-changed note only fires for real configuration changes."""
    volatile = re.compile(r"^(BR2_EXTERNAL_[A-Z0-9_]*_VERSION|BR2_VERSION_FULL)=")
    lines = [l for l in config_text.splitlines() if not volatile.match(l)]
    return "\n".join(lines)


def load_manifest(path):
    if not os.path.isfile(path):
        return None
    with open(path) as f:
        m = json.load(f)
    if m.get("version") != MANIFEST_VERSION:
        raise SystemExit("error: manifest %s has unsupported version %r" % (path, m.get("version")))
    return m


def write_manifest(path, manifest):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


# --------------------------------------------------------------------------
# graph propagation
# --------------------------------------------------------------------------

def reverse_graph(graph):
    """dep -> [dependents], from the direct dependency lists of ALL graph
    entries (virtual packages included: they are not rebuildable themselves,
    but chains like powervr -> libegl -> retroarch must pass through them)."""
    rgraph = defaultdict(set)
    for name, info in graph.items():
        for dep in info.get("dependencies", []):
            rgraph[dep].add(name)
    return rgraph


def forward_closure(name, graph):
    """name plus everything it transitively depends on (BFS over the direct
    dependency lists; virtual packages included -- they are part of the
    closure, callers intersect with built/stale names as needed)."""
    seen = {name}
    queue = deque([name])
    while queue:
        n = queue.popleft()
        for dep in graph.get(n, {}).get("dependencies", []):
            if dep not in seen:
                seen.add(dep)
                queue.append(dep)
    return seen


def compute_staleness(current, manifest, graph):
    """Content-based staleness: (stale, affected) dicts.

    stale    = built packages whose own inputs changed since the manifest
    affected = built packages with a stale dependency, transitively
               ({name: nearest stale ancestor})
    """
    old = manifest.get("packages", {})
    stale = {}
    for name, p in current.items():
        o = old.get(name)
        if o is None:
            continue    # new since manifest: informational only
        reasons = []
        if o.get("input") != p["input"]:
            op, pp = o.get("parts", {}), p["parts"]
            if op.get("mk") != pp["mk"]:
                reasons.append("mk")
            if op.get("config_in") != pp["config_in"]:
                reasons.append("Config.in")
            if op.get("patches") != pp["patches"]:
                reasons.append("patches")
            if op.get("kernel_patches") != pp["kernel_patches"]:
                reasons.append("kernel-patches")
            if op.get("drop") != pp.get("drop"):
                reasons.append("drop")
            if op.get("config") != pp["config"]:
                reasons.append("config")
            if not reasons:
                reasons.append("inputs")
        if sorted(o.get("deps", [])) != p["deps"]:
            reasons.append("dep-set")
        if reasons:
            stale[name] = reasons

    rgraph = reverse_graph(graph)
    affected = propagate(set(stale), rgraph, set(current))
    return stale, affected


def propagate(stale_seeds, rgraph, built_names):
    """Walk the full graph from the stale seeds. Returns {pkg: nearest stale
    ancestor} restricted to built packages; virtual packages are passed
    through without being reported."""
    affected = {}
    visited = set(stale_seeds)
    q = deque()
    for s in stale_seeds:
        q.append((s, s))
    while q:
        src, origin = q.popleft()
        for dep in rgraph.get(src, ()):
            if dep in visited:
                continue
            visited.add(dep)
            if dep in built_names:
                affected[dep] = origin
            q.append((dep, origin))
    return affected


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def find_orphans(graph, built, outdir):
    """Build dirs under <outdir>/build that no package claims.

    `built` maps package name -> entry with a "stamp_dir" (packages with a
    build directory on disk).  Virtual packages legitimately own (empty)
    stamp dirs, and a few build directories belong to buildroot/knulli
    infrastructure rather than to the package system -- neither is an
    orphan.  Shared by the report (info line) and --clean-orphans, so the
    preview and the cleanup can never disagree.
    """
    known_stamps = {p["stamp_dir"] for p in built.values()}
    for info in graph.values():
        if info.get("virtual") and info.get("stamp_dir"):
            known_stamps.add(info["stamp_dir"])
    build_root = os.path.join(outdir, "build")
    orphans = []
    if os.path.isdir(build_root):
        for d in sorted(os.listdir(build_root)):
            if d in ORPHAN_IGNORE or d.startswith(ORPHAN_IGNORE_PREFIXES):
                continue
            if os.path.join("build", d) in known_stamps:
                continue
            # links into the shared host store (docs/host-share.md), not ours to delete
            if os.path.islink(os.path.join(build_root, d)):
                continue
            if os.path.isdir(os.path.join(build_root, d)):
                orphans.append(d)
    return orphans


def dir_size(path):
    """Total size of a directory tree in bytes (symlinks not followed)."""
    total = 0
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_symlink():
                    continue
                if e.is_dir(follow_symlinks=False):
                    stack.append(e.path)
                else:
                    total += e.stat(follow_symlinks=False).st_size
            except OSError:
                pass
    return total


def human_size(n):
    f = float(n)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if f < 1024.0:
            return "%d %s" % (n, unit) if unit == "B" else "%.1f %s" % (f, unit)
        f /= 1024.0
    return "%.1f TiB" % f


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="knulli repo root (the br2-external)")
    ap.add_argument("--board", required=True, help="board name, e.g. a133")
    ap.add_argument("--output", help="output dir for the board (default: <repo>/output/<board>)")
    ap.add_argument("--raw", required=True, help="raw show-info output file")
    ap.add_argument("--manifest", help="manifest path (default: <output>/.knulli-stale/manifest.json)")
    ap.add_argument("--refresh", action="store_true", help="record current state as baseline and exit")
    ap.add_argument("--plan", action="store_true",
                    help="content-based dirclean list (stale + dependents), "
                         "one name per line on stdout; used by REBUILD=1")
    ap.add_argument("--plan-for", metavar="PKG",
                    help="with --plan: scope the list to PKG and its "
                         "transitive dependencies (used by <board>-pkg)")
    ap.add_argument("--mtime", action="store_true",
                    help="without a manifest, use mtimes (inputs newer than the newest stamp)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--all", action="store_true", help="list every stale/affected package")
    ap.add_argument("--quiet", action="store_true", help="only the summary line")
    ap.add_argument("--clean-orphans", action="store_true",
                    help="delete build dirs unknown to the package graph and exit "
                         "(removed/renamed packages, leftovers); destructive -- "
                         "preview with the normal check first")
    args = ap.parse_args()

    repo = os.path.realpath(args.repo)
    outdir = os.path.realpath(args.output) if args.output else os.path.join(repo, "output", args.board)
    manifest_path = args.manifest or os.path.join(outdir, ".knulli-stale", "manifest.json")
    config_path = os.path.join(outdir, ".config")

    if not os.path.isfile(config_path):
        raise SystemExit("error: %s not found -- configure the board first" % config_path)
    with open(config_path, encoding="utf-8", errors="replace") as f:
        config_text = f.read()

    # .config bits that steer patch resolution for every package.
    # NOTE: a docker-built board's .config carries /build/... paths; map them
    # onto this repo so checks work from either build mode.
    cfg = {"global_patch_dirs": [], "kernel_patch_dir": ""}
    for line in config_text.splitlines():
        if line.startswith("BR2_GLOBAL_PATCH_DIR="):
            val = expand_external_refs(line.split("=", 1)[1].strip('"'), repo)
            dirs = []
            for p in val.split():
                if not p:
                    continue
                p = de_dockerize(p if os.path.isabs(p) else os.path.join(repo, p), repo)
                dirs.append(p)
            cfg["global_patch_dirs"] = dirs
        elif line.startswith("BR2_LINUX_KERNEL_PATCH="):
            cfg["kernel_patch_dir"] = expand_external_refs(
                line.split("=", 1)[1].strip('"'), repo)

    with open(args.raw, encoding="utf-8", errors="replace") as f:
        graph = extract_show_info(f.read())

    # keep only packages that actually have a build directory on disk;
    # virtual packages (toolchain, skeleton, openssl, ...) build nothing and
    # must not become staleness seeds -- they only matter as graph nodes.
    built = {}
    n_virtual = 0
    for name, info in graph.items():
        if info.get("virtual"):
            n_virtual += 1
            continue
        stamp_dir = info.get("stamp_dir") or ""
        if not stamp_dir:
            continue
        abs_stamp = os.path.join(outdir, stamp_dir)
        if os.path.isdir(abs_stamp):
            built[name] = {
                "info": info,
                "stamp_dir": stamp_dir,
                "stamp_abs": abs_stamp,
                "deps": sorted(info.get("dependencies", [])),
            }

    if not built:
        raise SystemExit("error: no built packages found under %s/build" % outdir)

    # ---- clean-orphans mode: delete build dirs the graph does not know ----
    # Orphans are a graph-vs-disk question, so this is independent of the
    # manifest: it also works on boards that were never baselined.  The
    # empty-`built` guard above is the safety net against a failed or empty
    # show-info capture (which would otherwise make every build dir look
    # like an orphan); the Makefile target refreshes the graph immediately
    # before invoking this.
    if args.clean_orphans:
        build_root = os.path.join(outdir, "build")
        orphans = find_orphans(graph, built, outdir)
        if not orphans:
            print("%s: no orphan build dirs." % args.board)
            return 0
        freed = 0
        failed = []
        for d in orphans:
            full = os.path.join(build_root, d)
            size = dir_size(full)
            try:
                shutil.rmtree(full)
            except OSError as e:
                # e.g. dirs built as root by an older docker invocation
                # without -u -- report and keep going, never abort the
                # board's cleanup over one stubborn dir
                failed.append(d)
                print("FAILED %-45s %s" % (d, e))
                if isinstance(e, PermissionError):
                    print("      not owned by you (built as root?); remove "
                          "with:  sudo rm -rf %s" % full)
                continue
            freed += size
            print("removed %-45s %9s" % (d, human_size(size)))
        if failed:
            print("%s: %d of %d orphan dir(s) NOT removed (see above)"
                  % (args.board, len(failed), len(orphans)))
            return 1
        print("%s: removed %d orphan build dir(s), %s freed"
              % (args.board, len(orphans), human_size(freed)))
        return 0

    mkindex = MkIndex(repo)

    # compute current inputs for every built package
    current = {}
    for name, p in built.items():
        combined, parts, mk, files = package_inputs(name, p["info"], cfg, repo, mkindex,
                                                    config_text)
        p["input"] = combined
        p["parts"] = parts
        p["mk"] = mk
        p["files"] = files
        current[name] = p

    manifest = load_manifest(manifest_path)

    def record_baseline():
        import datetime
        entries = {
            name: {
                "stamp_dir": p["stamp_dir"],
                "version": p["info"].get("version", ""),
                "input": p["input"],
                "parts": p["parts"],
                "deps": p["deps"],
            }
            for name, p in current.items()
        }
        write_manifest(manifest_path, {
            "version": MANIFEST_VERSION,
            "board": args.board,
            "generated": datetime.datetime.now().isoformat(timespec="seconds"),
            "config_sha": sha256_bytes(stable_config_text(config_text).encode()),
            "packages": entries,
        })
        return len(entries)

    # ---- refresh mode: record baseline ----
    if args.refresh:
        n = record_baseline()
        if not args.json:
            print("baseline written: %s (%d packages)" % (manifest_path, n))
        else:
            print(json.dumps({"refreshed": True, "packages": n,
                              "manifest": manifest_path}))
        return 0

    # ---- no manifest yet: record one for future hash checks, and give an
    # immediate (noisy by nature) signal with the mtime heuristic ----
    first_run = manifest is None
    if first_run:
        record_baseline()
        if not (args.json or args.plan):
            print("note: no baseline found -- recorded one (%s) for future "
                  "hash-based checks. The report below uses the one-shot "
                  "mtime heuristic." % manifest_path)

    # ---- plan mode: content-based dirclean list, one package name per line
    # on stdout (stderr carries the human summary).  Used by
    # `make <board>-build REBUILD=1` (global) and `make <board>-pkg PKG=x`
    # (scoped via --plan-for).  No baseline yet -> empty plan: the mtime
    # heuristic is too noisy to drive destructive actions. ----
    if args.plan:
        if first_run:
            print("auto-rebuild: no baseline yet -- recorded one; "
                  "nothing to dirclean with this build.", file=sys.stderr)
            return 0
        stale, affected = compute_staleness(current, manifest, graph)
        if args.plan_for:
            # scoped plan: only the requested package and its dependency
            # closure -- stale members get dircleaned, affected ones (stale
            # dep, transitively) are included so buildroot rebuilds them:
            # its configure stamps do NOT invalidate on dep changes.
            pkg = args.plan_for
            if pkg not in graph:
                print("auto-rebuild: %r not in the package graph -- "
                      "building without a scoped plan." % pkg, file=sys.stderr)
                return 0
            closure = forward_closure(pkg, graph)
            need = set(stale) | set(affected)
            plan = sorted(p for p in closure if p in need)
            for name in plan:
                print(name)
            if plan:
                print("auto-rebuild plan (scoped to %s): %d package(s) to "
                      "dirclean" % (pkg, len(plan)), file=sys.stderr)
            else:
                print("auto-rebuild: %s and its dependencies are up to "
                      "date." % pkg, file=sys.stderr)
            return 0
        plan = sorted(stale) + sorted(n for n in affected if n not in stale)
        for name in plan:
            print(name)
        if plan:
            print("auto-rebuild plan: %d package(s) to dirclean "
                  "(%d stale, %d affected)" % (len(plan), len(stale), len(affected)),
                  file=sys.stderr)
        return 0

    if first_run or args.mtime:
        if not first_run and not args.json:
            print("note: --mtime mode checks input mtimes only (noisy by "
                  "nature); the manifest check is content-based.")
        return report_mtime(current, args.board, args, first_run)

    # ---- check mode: hash comparison ----
    old = manifest.get("packages", {})
    stale, affected = compute_staleness(current, manifest, graph)

    removed = sorted(set(old) - set(current))
    added = sorted(set(current) - set(old))

    # orphan build dirs: present on disk, unknown to the graph (see
    # find_orphans -- same list --clean-orphans removes)
    orphans = find_orphans(graph, current, outdir)

    config_changed = manifest.get("config_sha") != sha256_bytes(
        stable_config_text(config_text).encode())

    result = {
        "board": args.board,
        "built": len(current),
        "stale": {n: stale[n] for n in sorted(stale)},
        "affected": {n: affected[n] for n in sorted(affected)},
        "added": added,
        "removed": removed,
        "orphans": orphans,
        "config_changed": config_changed,
        "manifest": manifest_path,
    }
    return report_text(result, args) if not args.json else report_json(result, args)


# --------------------------------------------------------------------------
# reporting
# --------------------------------------------------------------------------

def _list(items, show_all):
    if show_all:
        return list(items)
    return list(items)[:MAX_LISTED]


def report_json(result, args):
    print(json.dumps(result, indent=1, sort_keys=True))
    return 1 if (result["stale"] or result["affected"]) else 0


def report_text(result, args):
    stale, affected = result["stale"], result["affected"]
    if args.quiet:
        print("%s: %d stale, %d affected (of %d built)" %
              (result["board"], len(stale), len(affected), result["built"]))
        return 1 if (stale or affected) else 0

    print("board: %s   built packages: %d" % (result["board"], result["built"]))
    if result["config_changed"]:
        print("note: .config changed since the manifest")

    if stale:
        print("\nSTALE (own inputs changed): %d" % len(stale))
        for name, reasons in _list(stale.items(), args.all):
            print("  %-40s %s" % (name, ", ".join(reasons)))
        if not args.all and len(stale) > MAX_LISTED:
            print("  ... %d more (--all)" % (len(stale) - MAX_LISTED))
    if affected:
        print("\nAFFECTED (a dependency is stale): %d" % len(affected))
        for name, src in _list(sorted(affected.items()), args.all):
            print("  %-40s <- %s" % (name, src))
        if not args.all and len(affected) > MAX_LISTED:
            print("  ... %d more (--all)" % (len(affected) - MAX_LISTED))

    extras = []
    if result["added"]:
        extras.append("%d new since manifest" % len(result["added"]))
    if result["removed"]:
        extras.append("%d removed" % len(result["removed"]))
    if result["orphans"]:
        orph = result["orphans"]
        shown = orph if args.all or len(orph) <= 10 else orph[:10]
        extras.append("%d orphan build dirs: %s%s"
                      % (len(orph), ", ".join(shown),
                         ", ..." if len(shown) < len(orph) else ""))
    if extras:
        print("\ninfo: " + "; ".join(extras))
        print("      full details: make %s-stale STALE_ARGS=--json" % result["board"])

    if not stale and not affected:
        print("\nnothing stale.")
        return 0

    total = len(stale) + len(affected)
    if result.get("first_run"):
        print("\n%s: %d package(s) flagged by the mtime heuristic (noisy). "
              "The baseline now reflects the current files; re-run "
              "`make %s-stale` for the content-based check." %
              (result["board"], total, result["board"]))
    else:
        print("\n%s: would need rebuild: %d packages. "
              "Accept current state with `make %s-stale-refresh`." %
              (result["board"], total, result["board"]))
    return 1


def report_mtime(current, board, args, first_run=False):
    """One-shot heuristic without a manifest: an input file (.mk, Config.in,
    patches) newer than the package's newest stamp suggests the package is
    out of date. Noisy by nature (mtimes change without content changes);
    the manifest mode is content-based and precise."""
    stale = {}
    for name, p in current.items():
        stamps = [os.path.join(p["stamp_abs"], fn)
                  for fn in os.listdir(p["stamp_abs"]) if fn.startswith(".stamp_")]
        if not stamps:
            continue
        newest = max(os.path.getmtime(s) for s in stamps)
        newer = [f for f in p.get("files", [])
                 if os.path.isfile(f) and os.path.getmtime(f) > newest]
        if newer:
            stale[name] = ["%d input file(s) newer than stamp, e.g. %s"
                           % (len(newer), os.path.relpath(newer[0], os.path.dirname(p["mk"] or ".")))]
    result = {
        "board": board,
        "built": len(current),
        "stale": stale,
        "affected": {},
        "added": [], "removed": [], "orphans": [],
        "config_changed": False,
        "manifest": None,
        "first_run": first_run,
    }
    return report_text(result, args)


if __name__ == "__main__":
    sys.exit(main())