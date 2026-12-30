#!/usr/bin/env python3
"""SUSFS port para sa Swiftz (branch: SUSFS) — build-time lang, isang script.

Patakbuhin sa root ng kernel tree:  python3 .github/apply_susfs.py

Ginagawa nito (walang naka-commit na edit, lahat sa build tree):
  1. Defconfig: CONFIG_KSU_MANUAL_HOOK=y -> "# CONFIG_KSU_MANUAL_HOOK is not set"
     at idagdag ang CONFIG_KSU_SUSFS=y + mga feature flag.
  2. Dinodownload ang SUSFS 4.9 (v2, pinned commit) mula sa GitHub mirror:
     fs/susfs.c, include/linux/susfs.h, include/linux/susfs_def.h,
     at ang 50_add_susfs_in_kernel-4.9.patch
  3. Ina-apply ang patch (patch -p1 --forward --fuzz=3).
  4. Post-fix para sa BakaSU:
     - ksu_su_compat_enabled ay static_key sa >=4.3 (BakaSU), hindi bool.
       Kaya ang patch na `extern bool` / `if (ksu_su_compat_enabled)` ay
       ginagawang `extern struct static_key_true` at
       `if (static_branch_unlikely(&ksu_su_compat_enabled))`.
     - fs/namei.c: kung wala ang CREATE_TRACE_POINTS block sa vendor 4.9,
       ini-insert ang susfs_def include sa tamang place bago mag-patch.
  5. Workflow: palitan ang CONFIG_KSU_MANUAL_HOOK=y -> CONFIG_KSU_SUSFS=y,
     at i-skip ang apply_hooks.py step (ang SUSFS patch na ang may call sites).
  6. Kung may reject: ilalabas ang buong listahan at mag-eexit 1. Walang
     silent failure.

Hiwalay ito sa apply_quickwins.py (magkaibang marker sa defconfig).
"""
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

DEFCONFIG = Path("arch/arm64/configs/certus_defconfig")
WORKFLOW = Path(".github/workflows/compare.yml")
HOOKS_STEP = "Remove old KSU hooks and add BakaSU manual hooks"

SUSFS_MIRROR = "https://raw.githubusercontent.com/wxx9248/susfs4ksu"
SUSFS_COMMIT = "71345ded5af28f55d76ebcdc7a9df9cea56111e1"

FILES = [
    ("kernel_patches/fs/susfs.c", "fs/susfs.c"),
    ("kernel_patches/include/linux/susfs.h", "include/linux/susfs.h"),
    ("kernel_patches/include/linux/susfs_def.h", "include/linux/susfs_def.h"),
]
PATCH_REMOTE = "kernel_patches/50_add_susfs_in_kernel-4.9.patch"

MARK = "# --- Swiftz: SUSFS ---"
BLOCK = MARK + """
CONFIG_KSU_SUSFS=y
CONFIG_KSU_SUSFS_SUS_PATH=y
CONFIG_KSU_SUSFS_SUS_MOUNT=y
CONFIG_KSU_SUSFS_SUS_KSTAT=y
CONFIG_KSU_SUSFS_SPOOF_UNAME=y
CONFIG_KSU_SUSFS_ENABLE_LOG=y
CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG=y
CONFIG_KSU_SUSFS_OPEN_REDIRECT=y
CONFIG_KSU_SUSFS_SUS_MAP=y
CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER=y
"""


def fail(msg):
    print("SUSFS FAILED: " + msg, file=sys.stderr)
    sys.exit(1)


def download(rel):
    url = f"{SUSFS_MIRROR}/{SUSFS_COMMIT}/{rel}"
    print("download:", url)
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def fetch_sources():
    for rel, local in FILES:
        data = download(rel)
        target = Path(local)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print("copied:", local, len(data), "bytes")
    p = download(PATCH_REMOTE)
    pfile = Path("/tmp/susfs.patch")
    pfile.write_bytes(p)
    print("patch saved:", pfile, len(p), "bytes")
    return pfile


def patch_defconfig():
    s = DEFCONFIG.read_text()
    s = re.sub(r"^CONFIG_KSU_MANUAL_HOOK=y\s*$",
               "# CONFIG_KSU_MANUAL_HOOK is not set", s, flags=re.M)
    if MARK in s:
        s = s[:s.index(MARK)].rstrip() + "\n"
    s = s.rstrip() + "\n\n" + BLOCK
    DEFCONFIG.write_text(s)
    print("defconfig: KSU_SUSFS=y, KSU_MANUAL_HOOK off")


def fixup_namei_pre():
    """Vendor 4.9 namei.c may lack the tracepoint block the patch expects."""
    p = Path("fs/namei.c")
    if not p.exists():
        print("namei: missing, skipped")
        return
    s = p.read_text()
    if "CONFIG_KSU_SUSFS" in s:
        print("namei: SUSFS already present")
        return
    if "CREATE_TRACE_POINTS" in s:
        print("namei: tracepoint block present, no fixup")
        return
    anchor = "#include <linux/namei.h>"
    if anchor not in s:
        print("namei: anchor not found; patch rejects will show what to fix")
        return
    add = ("\n#ifdef CONFIG_KSU_SUSFS\n"
           "#include <linux/susfs_def.h>\n"
           "#endif\n")
    s = s.replace(anchor, anchor + add, 1)
    p.write_text(s)
    print("namei: susfs_def include inserted (no tracepoint block)")


def apply_patch(pfile):
    cmd = ["patch", "-p1", "--forward", "--fuzz=3",
           "--no-backup-if-mismatch", "-i", str(pfile)]
    print("running:", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    rejects = []
    for line in out.splitlines():
        if any(k in line for k in ("FAILED", "Reversed", "can't find file", "Hunk #")):
            if "succeeded" not in line:
                rejects.append(line.strip())
    rej_files = sorted(str(x) for x in Path(".").rglob("*.rej"))
    if rej_files:
        rejects += rej_files
    if rejects:
        print("--- PATCH REJECTS (%d) ---" % len(rejects))
        for l in rejects:
            print("  " + l)
        print("--- PATCH OUTPUT TAIL ---")
        print(out[-5000:])
        fail("may reject ang patch — ipadala ang listahan para ma-fix")
    print("patch applied cleanly")


def fixup_su_compat_key():
    """BakaSU on >=4.3 defines ksu_su_compat_enabled as static_key_true.

    The 4.9-v2 patch was written for a SukiSU-Ultra variant where it is a
    plain bool, so rewrite the declaration and the three checks.
    """
    changed = False
    for fname in ("fs/exec.c", "fs/open.c", "fs/stat.c"):
        p = Path(fname)
        if not p.exists():
            continue
        s = p.read_text()
        if "extern bool ksu_su_compat_enabled" not in s:
            continue
        s = s.replace(
            "extern bool ksu_su_compat_enabled __read_mostly;",
            "#include <linux/jump_label.h>\n"
            "extern struct static_key_true ksu_su_compat_enabled;",
        )
        s = s.replace(
            "if (ksu_su_compat_enabled) {",
            "if (static_branch_unlikely(&ksu_su_compat_enabled)) {",
        )
        p.write_text(s)
        print("su_compat static_key fixed:", fname)
        changed = True
    if not changed:
        print("su_compat static_key: nothing to change")


def fixup_workflow():
    if not WORKFLOW.exists():
        print("workflow: missing, skipped")
        return
    s = WORKFLOW.read_text()
    changed = False
    if "CONFIG_KSU_MANUAL_HOOK=y" in s:
        s = s.replace("CONFIG_KSU_MANUAL_HOOK=y", "CONFIG_KSU_SUSFS=y")
        changed = True
    if HOOKS_STEP in s:
        s = re.sub(r"python3 \.github/apply_hooks\.py",
                   "echo 'skip apply_hooks.py: SUSFS patch owns hooks'", s)
        changed = True
    if changed:
        WORKFLOW.write_text(s)
        print("workflow: KSU_SUSFS=y, apply_hooks.py skipped")
    else:
        print("workflow: nothing to change")


if __name__ == "__main__":
    if not DEFCONFIG.exists():
        fail("patakbuhin sa root ng kernel tree (walang %s)" % DEFCONFIG)
    fixup_workflow()
    patch_defconfig()
    fixup_namei_pre()
    pfile = fetch_sources()
    apply_patch(pfile)
    fixup_su_compat_key()
    print("ALL SUSFS STEPS APPLIED")
