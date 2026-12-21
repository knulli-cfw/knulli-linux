#!/usr/bin/env python3
"""
knulli-audit-git-pins.py -- audit how git-fetched packages pin their source.

Buildroot packages with <PKG>_SITE_METHOD = git check out whatever
<PKG>_VERSION names: a full SHA (pinned, reproducible), or a tag/branch
(movable -- an upstream force-push or branch move silently changes what a
later rebuild fetches).  This tool enumerates every git-method package in
the tree, classifies the pin, cross-references which boards actually build
it (from the staleness manifests' show-info graphs), and reports the
kernel pins from configs/.  Read-only: it never modifies anything.

Trees scanned (relative to the repo root):
  package/            our tree -- the actionable set
  buildroot/package/  submodule (read-only) -- informational
  batocera/package/   submodule (read-only) -- informational
  board/              completeness
  configs/knulli-*    kernel pins (BR2_LINUX_KERNEL_CUSTOM_REPO_*)

With --resolve, every movable ref is looked up on its remote
(git ls-remote, threaded): branch vs tag vs absent, the currently
resolved SHA, and -- when the package's build dir carries a .git -- the
SHA that was actually built, so "the ref moved since the last build"
becomes visible.

Usage:
  knulli-audit-git-pins.py [--repo REPO] [--json] [--resolve]
                           [--our-tree-only] [--jobs N]
"""

import argparse
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

OUR_TREES = ["package"]
SUBMODULE_TREES = ["buildroot/package", "batocera/package"]
EXTRA_TREES = ["board"]

MK_METHOD_RE = re.compile(r'^([A-Za-z0-9_]+)_SITE_METHOD\s*[:?]?=\s*git\b',
                          re.M)
MK_METHOD_VAR_RE = re.compile(r'^\$\([A-Za-z0-9_]+(\.[A-Za-z0-9_]+)?\)'
                              r'_SITE_METHOD\s*[:?]?=\s*git\b', re.M)
ASSIGN_RE = re.compile(r'^([A-Za-z0-9_]+)\s*[:?]?=\s*(.*)$', re.M)
GITHUB_CALL_RE = re.compile(r'\$\(\s*call\s+github\s*,\s*([^,\s)]+)'
                            r'\s*,\s*([^,\s)]+)')
HEX_RE = re.compile(r'[0-9a-fA-F]{7,64}')
# git-describe spelling: <tag>-<n>-g<sha> -- the -g<sha> suffix identifies
# the exact commit, so these are effectively pinned even though the whole
# string is not a ref on the remote
DESCRIBE_RE = re.compile(r'-g[0-9a-fA-F]{7,40}$')

KERNEL_GIT_RE = re.compile(r'^BR2_LINUX_KERNEL_CUSTOM_GIT\s*[:?]?=\s*y\b',
                           re.M)
KERNEL_URL_RE = re.compile(r'^BR2_LINUX_KERNEL_CUSTOM_REPO_URL\s*[:?]?=\s*"([^"]*)"',
                           re.M)
KERNEL_VER_RE = re.compile(r'^BR2_LINUX_KERNEL_CUSTOM_REPO_VERSION\s*[:?]?=\s*"([^"]*)"',
                           re.M)


def classify_version(v):
    """sha = pinned commit (full/short SHA, or a git-describe string whose
    -g<sha> suffix identifies the commit), ref = movable tag/branch,
    dynamic = version built from other variables (cannot be resolved
    statically), missing = unset."""
    if v is None or not v.strip():
        return "missing"
    s = v.strip().strip('"').strip("'")
    if "$(call" in s or "$(" in s:
        return "dynamic"
    if HEX_RE.fullmatch(s) or DESCRIBE_RE.search(s):
        return "sha"
    return "ref"


def expand_once(value, defined):
    """Expand a single $(VAR) reference when VAR is defined in the file."""
    if value is None:
        return None
    m = re.fullmatch(r'\$\(([A-Za-z0-9_]+)\)\s*', value.strip())
    if m and m.group(1) in defined:
        return defined[m.group(1)]
    return value


def site_url(site_raw):
    """Best-effort clone URL for ls-remote: plain site, or $(call github,...)."""
    if not site_raw:
        return None
    s = site_raw.strip().strip('"').strip("'")
    m = GITHUB_CALL_RE.search(s)
    if m:
        return "https://github.com/%s/%s.git" % (m.group(1), m.group(2))
    if s.startswith("http://") or s.startswith("https://") or s.startswith("git@"):
        return s
    return None


def scan_mk_tree(repo, tree, label):
    """Every .mk in `tree` that fetches via git."""
    root = os.path.join(repo, tree)
    entries = []
    if not os.path.isdir(root):
        return entries
    for dirpath, _dirs, files in os.walk(root):
        for fn in sorted(files):
            if not fn.endswith(".mk"):
                continue
            path = os.path.join(dirpath, fn)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            matches = MK_METHOD_RE.findall(text)
            var_matches = bool(MK_METHOD_VAR_RE.search(text))
            if not matches and not var_matches:
                continue
            defined = {}
            for k, v in ASSIGN_RE.findall(text):
                defined.setdefault(k, v)
            pkg = fn[:-3]
            hash_file = os.path.exists(os.path.join(dirpath, fn[:-3] + ".hash"))
            if matches:
                prefix = matches[0]
                version = expand_once(defined.get(prefix + "_VERSION"), defined)
                site = defined.get(prefix + "_SITE")
                entries.append({
                    "tree": label, "path": os.path.relpath(path, repo),
                    "pkg": pkg, "prefix": prefix,
                    "version": version, "site": site,
                    "class": classify_version(version),
                    "hash_file": hash_file,
                })
            else:
                # $(PKG)_SITE_METHOD = git -- prefix unknown, manual look
                entries.append({
                    "tree": label, "path": os.path.relpath(path, repo),
                    "pkg": pkg, "prefix": "$(PKG)",
                    "version": None, "site": None,
                    "class": "missing", "hash_file": hash_file,
                })
    return entries


def scan_kernel_pins(repo):
    """Kernel repo+ref pins from configs/knulli-*, aggregated per board."""
    boards = {}
    for path in sorted(glob.glob(os.path.join(repo, "configs", "knulli-*"))):
        base = os.path.basename(path)
        board = re.sub(r'\.board$', '', re.sub(r'_defconfig$', '', base))
        board = re.sub(r'^knulli-', '', board)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        url = KERNEL_URL_RE.search(text)
        ver = KERNEL_VER_RE.search(text)
        git = bool(KERNEL_GIT_RE.search(text))
        if not (git or url or ver):
            continue
        rec = boards.setdefault(board, {"board": board, "custom_git": False,
                                        "url": None, "version": None,
                                        "files": []})
        rec["custom_git"] = rec["custom_git"] or git
        rec["files"].append(base)
        if url:
            u = url.group(1)
            if rec["url"] and rec["url"] != u:
                rec.setdefault("inconsistent", []).append(base + ": url")
            rec["url"] = u
        if ver:
            v = ver.group(1)
            if rec["version"] and rec["version"] != v:
                rec.setdefault("inconsistent", []).append(base + ": version")
            rec["version"] = v
    for rec in boards.values():
        rec["class"] = classify_version(rec["version"])
    return list(boards.values())


_KS = {}
_GRAPH_CACHE = {}


def _ks(repo):
    """The staleness tool, imported for its show-info parser."""
    if "ks" not in _KS:
        spec = importlib.util.spec_from_file_location(
            "knulli_stale", os.path.join(repo, "scripts", "knulli-stale.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _KS["ks"] = m
    return _KS["ks"]


def _graph_of(repo, board):
    """Parsed show-info graph for a board, cached (None if unusable)."""
    if board in _GRAPH_CACHE:
        return _GRAPH_CACHE[board]
    graph = None
    raw = os.path.join(repo, "output", board, ".knulli-stale", "show-info.raw")
    if os.path.isfile(raw):
        try:
            with open(raw, encoding="utf-8", errors="replace") as f:
                graph = _ks(repo).extract_show_info(f.read())
        except Exception:
            graph = None
    _GRAPH_CACHE[board] = graph
    return graph


def load_built_graphs(repo):
    """pkg -> sorted list of boards that build it (show-info graphs)."""
    built = {}
    outdir = os.path.join(repo, "output")
    if not os.path.isdir(outdir):
        return built, []
    boards_all = []
    for board in sorted(os.listdir(outdir)):
        graph = _graph_of(repo, board)
        if not graph:
            continue
        boards_all.append(board)
        for name, info in graph.items():
            if info.get("virtual"):
                continue
            built.setdefault(name, []).append(board)
    return built, boards_all


def _stamp_dir_of(repo, board, pkg):
    graph = _graph_of(repo, board)
    return (graph or {}).get(pkg, {}).get("stamp_dir")


def resolve_ref(url, ref, timeout=25):
    """(kind, sha, note) for one ref on its remote. kind: branch/tag/
    absent/error. sha is the peeled commit SHA when the remote advertises
    one (annotated tags), else the ref's own SHA."""
    if not url:
        return "error", None, "no site URL"
    candidates = [url]
    if not url.endswith(".git"):
        candidates.append(url.rstrip("/") + ".git")
    # "origin/xyz" is a local remote-tracking spelling; the remote itself
    # carries it as plain "xyz"
    stems = [ref]
    if ref.startswith("origin/"):
        stems.append(ref[len("origin/"):])
    refspecs = []
    for st in stems:
        refspecs += ["refs/heads/" + st, "refs/tags/" + st,
                     "refs/tags/" + st + "^{}"]
    last_err = "unreachable"
    for u in candidates:
        try:
            p = subprocess.run(
                ["git", "ls-remote", u] + refspecs,
                capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            last_err = "timeout"
            continue
        except OSError as e:
            last_err = str(e)
            continue
        if p.returncode != 0:
            last_err = (p.stderr.strip().splitlines() or ["ls-remote failed"])[0][:100]
            continue
        heads, tags, peeled = [], [], []
        for line in p.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) != 2:
                continue
            # ls-remote line format: <sha>\t<refname>
            sha_, refname = parts
            if any(refname == "refs/heads/" + st for st in stems):
                heads.append(sha_)
            elif any(refname == "refs/tags/" + st + "^{}" for st in stems):
                peeled.append(sha_)
            elif any(refname == "refs/tags/" + st for st in stems):
                tags.append(sha_)
        if heads:
            return "branch", heads[0], None
        if peeled:
            return "tag", peeled[0], None
        if tags:
            return "tag", tags[0], None
        return "absent", None, "ref not found on remote"
    return "error", None, last_err


def built_head(repo, board, stamp_dir):
    """SHA actually checked out in a package's build dir, if it carries
    a .git (buildroot's git backend does not always leave one)."""
    if not (board and stamp_dir):
        return None
    d = os.path.join(repo, "output", board, stamp_dir)
    if not os.path.isdir(os.path.join(d, ".git")):
        return None
    try:
        p = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        return p.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def resolve_all(repo, entries, kernels, built_graphs, jobs):
    """Fill in resolution data for every movable (class=ref) entry."""
    work = []  # (url, ref)
    for e in entries:
        if e["class"] == "ref":
            work.append((site_url(e["site"]), e["version"].strip()))
    for k in kernels:
        if k["class"] == "ref" and k["version"]:
            work.append((k["url"], k["version"].strip()))
    unique = sorted({(u, r) for u, r in work if u and r})

    results = {}
    if unique:
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            futs = {ex.submit(resolve_ref, u, r): (u, r) for u, r in unique}
            for fut, key in futs.items():
                results[key] = fut.result()

    for e in entries:
        if e["class"] != "ref":
            continue
        key = (site_url(e["site"]), (e["version"] or "").strip())
        kind, sha, note = results.get(key, ("error", None, "not resolved"))
        e["resolved_kind"], e["resolved_sha"], e["resolve_note"] = kind, sha, note
        if kind in ("branch", "tag") and sha:
            heads = []
            for b in built_graphs.get(e["pkg"], []):
                h = built_head(repo, b, _stamp_dir_of(repo, b, e["pkg"]))
                if h:
                    heads.append((b, h))
            e["built_heads"] = heads
            e["moved"] = any(h != sha for _b, h in heads) if heads else None

    for k in kernels:
        if k["class"] != "ref":
            continue
        key = (k["url"], (k["version"] or "").strip())
        kind, sha, note = results.get(key, ("error", None, "not resolved"))
        k["resolved_kind"], k["resolved_sha"], k["resolve_note"] = kind, sha, note
        if kind in ("branch", "tag") and sha:
            # kernel package in the graph is named "linux"
            h = built_head(repo, k["board"], _stamp_dir_of(repo, k["board"], "linux"))
            k["built_head"] = h
            k["moved"] = (h != sha) if h else None
    return results


def report_text(repo, entries, kernels, boards_all, resolved):
    ours = [e for e in entries if e["tree"] in ("our tree", "board")]
    subs = [e for e in entries if e["tree"] == "submodule"]
    sev = {"ref": 0, "dynamic": 1, "missing": 2, "sha": 3}

    print("git-pin audit: %s" % os.path.realpath(repo))
    print()
    print("== summary ==")
    for label, group in (("our tree (actionable)", ours),
                         ("submodules (read-only)", subs)):
        counts = {}
        for e in group:
            counts[e["class"]] = counts.get(e["class"], 0) + 1
        print("  %-26s %3d git packages   %s" %
              (label, len(group),
               "  ".join("%s=%d" % (c, counts.get(c, 0))
                         for c in ("sha", "ref", "dynamic", "missing"))))
    kcounts = {}
    for k in kernels:
        kcounts[k["class"]] = kcounts.get(k["class"], 0) + 1
    print("  %-26s %3d boards pinned    %s" %
          ("kernel pins (configs/)", len(kernels),
           "  ".join("%s=%d" % (c, kcounts.get(c, 0))
                     for c in ("sha", "ref", "dynamic", "missing"))))
    print("  built graphs cross-referenced: %s" % ", ".join(boards_all))
    print()

    def row(e):
        v = (e["version"] or "(none)")
        v = v if len(v) <= 44 else v[:41] + "..."
        bl = e.get("built_on", [])
        built = ",".join(bl[:3]) + ("+%d" % (len(bl) - 3) if len(bl) > 3 else "")
        built = built or "-"
        line = "  %-7s %-38s %-44s %-14s %s" % (
            e["class"], e["pkg"], v, built,
            e["path"].split("/")[0] + ("/" + e["path"].split("/")[1]
                                       if len(e["path"].split("/")) > 2 else ""))
        if resolved and e["class"] == "ref":
            line += "   -> %s" % e.get("resolved_kind", "?")
            if e.get("resolved_sha"):
                line += "@%s" % e["resolved_sha"][:10]
            if e.get("moved"):
                line += "  MOVED since build"
            elif e.get("moved") is False:
                line += "  (built=%s)" % e["built_heads"][0][1][:10]
            if e.get("resolve_note") and e["resolved_kind"] == "error":
                line += "  [%s]" % e["resolve_note"]
        return line

    print("== our tree: every git package ==")
    for e in sorted(ours, key=lambda x: (sev.get(x["class"], 9),
                                         -len(x.get("built_on", [])), x["pkg"])):
        print(row(e))
    print()

    sub_refs = [e for e in subs if e["class"] != "sha"]
    print("== submodules: movable pins (informational -- read-only) ==")
    if not sub_refs:
        print("  none")
    for e in sorted(sub_refs, key=lambda x: (sev.get(x["class"], 9),
                                             -len(x.get("built_on", [])), x["pkg"])):
        print(row(e))
    n_sha = len(subs) - len(sub_refs)
    print("  (%d submodule packages are SHA-pinned)" % n_sha)
    print()

    print("== kernel pins (configs/knulli-*) ==")
    patch_map = _kernel_patch_map(repo)
    for k in sorted(kernels, key=lambda x: (sev.get(x["class"], 9), x["board"])):
        v = k["version"] or "(none)"
        line = "  %-7s %-16s %-40s %s" % (k["class"], k["board"], v,
                                          k["url"] or "(no URL)")
        if resolved and k["class"] == "ref":
            line += "   -> %s" % k.get("resolved_kind", "?")
            if k.get("resolved_sha"):
                line += "@%s" % k["resolved_sha"][:10]
            if k.get("moved"):
                line += "  MOVED since build (built=%s)" % (k.get("built_head") or "?")[:10]
        if k.get("inconsistent"):
            line += "  INCONSISTENT: %s" % ", ".join(k["inconsistent"])
        print(line)
        patches = patch_map.get(k["board"], [])
        pt = ", ".join(patches[:2])
        if len(patches) > 2:
            pt += "+%d" % (len(patches) - 2)
        print("          configs: %s   patches: %s" %
              (", ".join(k["files"]), pt or "-"))


def _kernel_patch_map(repo):
    """board -> linux patch dirs under board/<vendor>/<board>/..."""
    m = {}
    board_root = os.path.join(repo, "board")
    for dirpath, _dirs, _files in os.walk(board_root):
        if os.path.basename(dirpath) != "linux_patches":
            continue
        rel = os.path.relpath(dirpath, board_root)
        parts = rel.split(os.sep)
        if len(parts) >= 2:
            m.setdefault(parts[1], []).append(os.path.relpath(dirpath, repo))
    return m


def report_json(repo, entries, kernels, boards_all, resolved):
    print(json.dumps({"repo": os.path.realpath(repo),
                      "boards": boards_all,
                      "packages": entries,
                      "kernel_pins": kernels}, indent=1, sort_keys=True))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))),
        help="knulli repo root (default: parent of this script's dir)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--resolve", action="store_true",
                    help="look up every movable ref on its remote "
                         "(network; git ls-remote, threaded)")
    ap.add_argument("--our-tree-only", action="store_true",
                    help="skip the submodule trees")
    ap.add_argument("--jobs", type=int, default=8,
                    help="parallel ls-remote workers with --resolve (default 8)")
    args = ap.parse_args()

    repo = os.path.realpath(args.repo)
    trees = OUR_TREES + ([] if args.our_tree_only else SUBMODULE_TREES) + EXTRA_TREES
    entries = []
    for tree in trees:
        label = ("our tree" if tree in OUR_TREES
                 else "submodule" if tree in SUBMODULE_TREES else "board")
        entries.extend(scan_mk_tree(repo, tree, label))

    kernels = scan_kernel_pins(repo)
    built_graphs, boards_all = load_built_graphs(repo)
    for e in entries:
        e["built_on"] = sorted(built_graphs.get(e["pkg"], []))

    resolved = False
    if args.resolve:
        resolve_all(repo, entries, kernels, built_graphs, args.jobs)
        resolved = True

    if args.json:
        report_json(repo, entries, kernels, boards_all, resolved)
    else:
        report_text(repo, entries, kernels, boards_all, resolved)
    return 0


if __name__ == "__main__":
    sys.exit(main())