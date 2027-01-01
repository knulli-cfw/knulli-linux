#!/usr/bin/env python3
"""Decide whether a prebuilt drop needs a refresh (docs/build-drops.md).

  need   --kind K --board B            print why the drop B uses is outdated, or nothing
  key    --kind K --board B            hash of what the drop is made from, taken before a build
  same   --kind K --board B            exit 0 if the tree built nothing since the last harvest
  record --kind K --board B --key KEY  the drop was just made (or found unchanged)
  partial --kind cores --board B       name the cores missing from the drop

kinds: cores      the overlay, super-patches and pinned revision; --tree is output/
       emulators  B is the reference board, --tree its emulators-drop tree
       armhf      --tree is output/B_armhf_libs

State is <cache>/drop/.<name>.inputs, next to the drop: inside it, a changed
state would look like a changed drop and reinstall it.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SUPER = os.path.join(REPO, "package/cores/libretro-super")
EMUS = os.path.join(REPO, "package/emulators/knulli-emulators-drop")
SKIP_DIRS = {".git", "__pycache__"}


def field(path, name):
    try:
        for line in open(path):
            cols = line.split()
            if len(cols) > 1 and cols[0] == name:
                return cols[1]
    except OSError:
        pass
    return ""


def drop_dir(a):
    dev = os.path.join(SUPER, "overlay/devices", a.board + ".device")
    if a.kind == "armhf":
        return os.path.join(REPO, "armhf-cache/drop", a.board)
    name = field(dev, "PROFILE")
    if not name:
        sys.exit("knulli-drop: no PROFILE for %s in %s" % (a.board, dev))
    if a.kind == "cores":
        return os.path.join(REPO, "cores-cache/drop", name)
    gpu = field(dev, "GPU")
    return os.path.join(REPO, "emulators-cache/drop", name + ("-" + gpu if gpu not in ("", "mali") else ""))


def state_file(a):
    d = drop_dir(a)
    return os.path.join(os.path.dirname(d), "." + os.path.basename(d) + ".inputs")


def load_state(a):
    try:
        return json.load(open(state_file(a)))
    except (OSError, ValueError):
        return {}


def walk(top, want=lambda rel: True):
    for dp, dn, fn in os.walk(top):
        dn[:] = sorted(d for d in dn if d not in SKIP_DIRS)
        for f in sorted(fn):
            p = os.path.join(dp, f)
            if want(os.path.relpath(p, top)):
                yield p


def hash_files(files):
    h = hashlib.sha256()
    for p in files:
        data = os.readlink(p).encode() if os.path.islink(p) else open(p, "rb").read()
        h.update(("%s\0%s\n" % (os.path.relpath(p, REPO), hashlib.sha256(data).hexdigest())).encode())
    return h.hexdigest()


def cores_files(profile):
    def want(rel):
        # devices/ is image policy; the other profiles build other drops
        return not rel.startswith("devices/") and not rel.endswith((".md", "~")) \
            and (not rel.startswith("profiles/") or rel == "profiles/%s.profile" % profile)
    yield from walk(os.path.join(SUPER, "overlay"), want)
    yield from walk(os.path.join(SUPER, "super-patches"))
    yield os.path.join(SUPER, "build-cores.sh")


def config_inputs(a):
    """What decides which packages the tree builds, apart from their recipes."""
    board = a.board + ("_armhf_libs" if a.kind == "armhf" else "")
    yield from walk(os.path.join(REPO, "configs"), lambda r: not re.search(r"_defconfig|\.tmpl\d$", r)
                    and (not r.endswith(".board") or r == "knulli-%s.board" % board))
    yield os.path.join(REPO, "Config.in")
    for top in ("package", "batocera/package", "buildroot"):
        yield from walk(os.path.join(REPO, top), lambda r: os.path.basename(r).startswith("Config.in")
                        and not r.startswith(("dl/", "output/")))
    if a.kind == "armhf":
        yield os.path.join(REPO, "package/system/knulli-armhf-drop/harvest-armhf.sh")
    else:
        yield os.path.join(EMUS, "emulators.set")
        yield os.path.join(EMUS, "harvest-drop.py")


def key(a):
    if a.kind != "cores":
        return hash_files(config_inputs(a))
    rev = re.search(r"^LIBRETRO_SUPER_VERSION *= *(\S+)",
                    open(os.path.join(SUPER, "libretro-super.mk")).read(), re.M).group(1)
    return hashlib.sha256((rev + hash_files(cores_files(os.path.basename(drop_dir(a))))).encode()).hexdigest()


def tree_key(a):
    """Which target package builds the tree holds."""
    if a.kind == "cores":
        return ""
    h = hashlib.sha256()
    build = os.path.join(a.tree, "build")
    for d in sorted(os.listdir(build)):
        s = os.path.join(build, d, ".stamp_target_installed")
        if not d.startswith("host-") and os.path.isfile(s):
            h.update(("%s %d\n" % (d, os.stat(s).st_mtime_ns)).encode())
    for f in (["harvest-drop.py", "emulators.set"] if a.kind == "emulators" else []):
        h.update(open(os.path.join(EMUS, f), "rb").read())
    if a.kind == "armhf":
        h.update(open(os.path.join(REPO, "package/system/knulli-armhf-drop/harvest-armhf.sh"), "rb").read())
    return h.hexdigest()


def outdated(a):
    """Packages the tree would rebuild or never finished."""
    raw = os.path.join(a.tree, ".knulli-stale/show-info.raw")
    if not os.path.isfile(raw):
        return ["(never checked)"]
    scope = ""
    if a.kind == "emulators":
        cmd = [sys.executable, "-B", os.path.join(EMUS, "harvest-drop.py"), "--print-targets",
               "--config", os.path.join(a.tree, ".config"), "--set", os.path.join(EMUS, "emulators.set")]
        for d in ("batocera/package/batocera/emulators", "batocera/package/batocera/ports",
                  "batocera/package/batocera/libraries", "package/emulators", "package/emulators/ports"):
            cmd += ["--pkgdirs", os.path.join(REPO, d)]
        scope = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()
    r = subprocess.run([sys.executable, "-B", os.path.join(REPO, "scripts/knulli-stale.py"), "--repo", REPO,
                        "--board", os.path.basename(a.tree), "--output", a.tree, "--raw", raw,
                        "--plan", "--unfinished", "--plan-for", scope],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode:
        return ["(check failed)"]
    return r.stdout.split()


def need(a):
    d = drop_dir(a)
    if not os.path.isfile(os.path.join(d, "drop.info")):
        return "no drop yet"
    st = load_state(a)
    if a.kind == "cores":
        prof = os.path.join(SUPER, "overlay/profiles", os.path.basename(d) + ".profile")
        if not os.path.isdir(os.path.join(a.tree, field(prof, "SYSROOT_BOARD"), "host/bin")):
            print("knulli-drop: no %s sysroot here, keeping %s as it is"
                  % (field(prof, "SYSROOT_BOARD"), os.path.relpath(d, REPO)), file=sys.stderr)
            return ""
    else:
        if not os.path.isfile(os.path.join(a.tree, ".config")):
            # rebuilding it all from nothing is a decision for the explicit target
            print("knulli-drop: %s has no build tree here to check, keeping it as it is"
                  % os.path.relpath(d, REPO), file=sys.stderr)
            return ""
        old = outdated(a)
        if old:
            return " ".join(old[:12]) + (" and %d more" % (len(old) - 12) if len(old) > 12 else "")
        if st.get("tree") != tree_key(a):
            return "built but not harvested"
    if st.get("key") != key(a):
        return "recipes or configuration changed" if st else "no record of what it was made from"
    return ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("need", "key", "same", "record", "partial"))
    ap.add_argument("--kind", required=True, choices=("cores", "emulators", "armhf"))
    ap.add_argument("--board", required=True)
    ap.add_argument("--tree", default="")
    ap.add_argument("--key", default="")
    a = ap.parse_args()
    if not a.tree and (a.kind != "cores" or a.cmd == "need"):
        ap.error("--tree is required")
    if a.cmd == "need":
        reason = need(a)
        if reason:
            print(reason)
    elif a.cmd == "key":
        print(key(a))
    elif a.cmd == "partial":
        p = os.path.join(drop_dir(a), "PARTIAL")
        if os.path.isfile(p):
            print("WARNING: cores that failed to build and are not in the image: "
                  + " ".join(open(p).read().split()))
    elif a.cmd == "same":
        return 0 if os.path.isfile(os.path.join(drop_dir(a), "drop.info")) \
            and load_state(a).get("tree") == tree_key(a) else 1
    else:
        path = state_file(a)
        with open(path + ".tmp", "w") as f:
            json.dump({"key": a.key, "tree": tree_key(a)}, f)
        os.replace(path + ".tmp", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
