#!/usr/bin/env python3
"""SUSFS port para sa Swiftz (branch: SUSFS) — build-time lang, isang script.

Patakbuhin sa root ng kernel tree:  python3 .github/apply_susfs.py

Ginagawa nito (walang naka-commit na edit, lahat sa build tree):
  1. Defconfig: CONFIG_KSU_MANUAL_HOOK=y -> off, dagdag ang CONFIG_KSU_SUSFS=y
     + mga feature flag.
  2. Binubura ang lumang CONFIG_KSU block na inilagay ng apply_hooks.py sa
     7 patched files bago i-apply ang SUSFS patch.
  3. Dinodownload ang SUSFS 4.9-v2 (pinned commit) at ina-apply ang patch:
     patch -p1 --forward --fuzz=3
  4. Post-fix para sa Swiftz tree + BakaSU:
     - ksu_su_compat_enabled -> static_key_true + static_branch_unlikely
       sa fs/exec.c, fs/open.c, fs/stat.c
     - fs/proc/cmdline.c: ang vendor file ay iba sa expected; isinusulat
       muli nang malinis na may tamang SUSFS_SPOOF_CMDLINE hook
     - fs/susfs.c: idinadagdag ang no-op stubs ng
       susfs_parse_priority_app_strings() at
       susfs_parse_sus_path_app_strings() na tinatawag ng BakaSU
       throne_tracker.c (wala pa sa v2.3.0 4.9 backport)
  5. Kung may reject sa patch: ilalabas ang listahan at mag-eexit 1.
"""
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

DEFCONFIG = Path("arch/arm64/configs/certus_defconfig")
WORKFLOW = Path(".github/workflows/compare.yml")

SUSFS_MIRROR = "https://raw.githubusercontent.com/wxx9248/susfs4ksu"
SUSFS_COMMIT = "71345ded5af28f55d76ebcdc7a9df9cea56111e1"

FILES = [
    ("kernel_patches/fs/susfs.c", "fs/susfs.c"),
    ("kernel_patches/include/linux/susfs.h", "include/linux/susfs.h"),
    ("kernel_patches/include/linux/susfs_def.h", "include/linux/susfs_def.h"),
]
PATCH_REMOTE = "kernel_patches/50_add_susfs_in_kernel-4.9.patch"

HOOK_FILES = [
    "fs/exec.c", "fs/open.c", "fs/stat.c", "fs/read_write.c",
    "kernel/sys.c", "kernel/reboot.c", "drivers/input/input.c",
]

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

CMDLINE_C = r'''#include <linux/fs.h>
#include <linux/init.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>

#ifdef CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG
extern struct static_key_false susfs_is_fake_cmdline_or_bootconfig_buffer_set;
extern void susfs_spoof_cmdline_or_bootconfig(struct seq_file *m);
#endif

static int cmdline_proc_show(struct seq_file *m, void *v)
{
#ifdef CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG
	if (static_branch_likely(&susfs_is_fake_cmdline_or_bootconfig_buffer_set)) {
		susfs_spoof_cmdline_or_bootconfig(m);
		return 0;
	}
#endif
	seq_printf(m, "%s\n", saved_command_line);
	return 0;
}

static int cmdline_proc_open(struct inode *inode, struct file *file)
{
	return single_open(file, cmdline_proc_show, NULL);
}

static const struct file_operations cmdline_proc_fops = {
	.open		= cmdline_proc_open,
	.read		= seq_read,
	.llseek		= seq_lseek,
	.release	= single_release,
};

static int __init proc_cmdline_init(void)
{
	proc_create("cmdline", 0, NULL, &cmdline_proc_fops);
	return 0;
}
fs_initcall(proc_cmdline_init);
'''

BAKA_STUBS = """
/* --- Swiftz: BakaSU compatibility stubs ---
 * BakaSU's throne_tracker.c calls these UID-filter app-string parsers.
 * They arrived in SILFS upstream after the 4.9 backport (v2.3.0), so on
 * 4.9 they are no-ops. The sus path / priority uid filter still works
 * for the per-uid bitmap path without app package names.
 */
void susfs_parse_priority_app_strings(void) { }
void susfs_parse_sus_path_app_strings(void) { }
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
    s = s.replace("CONFIG_KSU_MANUAL_HOOK=y",
                  "# CONFIG_KSU_MANUAL_HOOK is not set")
    if MARK in s:
        s = s[:s.index(MARK)].rstrip() + "\n"
    s = s.rstrip() + "\n\n" + BLOCK
    DEFCONFIG.write_text(s)
    print("defconfig: KSU_SUSFS=y, KSU_MANUAL_HOOK off")


def strip_ksu_blocks(s):
    lines = s.splitlines(True)
    out = []
    i = 0
    removed = 0
    while i < len(lines):
        l = lines[i]
        is_ksu_if = (
            re.match(r'^[ \\t]*#[ \\t]*(?:ifdef|ifndef)[ \\t]+CONFIG_KSU\\w*', l)
            or re.match(r'^[ \\t]*#[ \\t]*if[ \\t]+(?:defined\\()?CONFIG_KSU\\w*', l)
        )
        if is_ksu_if:
            depth = 0
            while i < len(lines):
                if re.match(r'^[ \\t]*#[ \\t]*if', lines[i]):
                    depth += 1
                elif re.match(r'^[ \\t]*#[ \\t]*endif', lines[i]):
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            removed += 1
            continue
        out.append(l)
        i += 1
    return "".join(out), removed


def cleanup_apply_hooks_blocks():
    for fname in HOOK_FILES:
        p = Path(fname)
        if not p.exists():
            print("cleanup: missing", fname)
            continue
        s = p.read_text()
        if "CONFIG_KSU" not in s:
            print("cleanup: clean", fname)
            continue
        clean, n = strip_ksu_blocks(s)
        if "CONFIG_KSU" in clean:
            fail("old KSU blocks still in %s after cleanup" % fname)
        if clean != s:
            p.write_text(clean)
        print("cleanup: %s removed %d old KSU block(s)" % (fname, n))


def fixup_namei_pre():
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
    add = ("\\n#ifdef CONFIG_KSU_SUSFS\\n"
           "#include <linux/susfs_def.h>\\n"
           "#endif\\n")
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
    print("--- patch output (tail) ---")
    print(out[-4000:])
    if rejects:
        print("--- PATCH REJECTS (%d) ---" % len(rejects))
        for l in rejects:
            print("  " + l)
        fail("may reject ang patch — ipadala ang listahan para ma-fix")
    print("patch applied cleanly")


def fixup_su_compat_key():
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
            "#include <linux/jump_label.h>\\n"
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


def fixup_cmdline():
    """Vendor cmdline.c is much simpler than the upstream one the patch
    expects; fuzz landed the hunk in the wrong place. Write a clean file."""
    p = Path("fs/proc/cmdline.c")
    if not p.exists():
        print("cmdline: missing, skipped")
        return
    p.write_text(CMDLINE_C)
    print("cmdline: rewritten clean with SUSFS cmdline spoof hook")


def add_baka_stubs():
    p = Path("fs/susfs.c")
    if not p.exists():
        print("susfs.c: missing, skipped")
        return
    s = p.read_text()
    if "susfs_parse_priority_app_strings" in s:
        print("susfs.c: baka stubs already present")
        return
    s = s.rstrip() + "\\n" + BAKA_STUBS
    p.write_text(s)
    print("susfs.c: BakaSU app-string parser stubs added")


def fixup_workflow():
    if not WORKFLOW.exists():
        return
    try:
        s = WORKFLOW.read_text()
    except OSError:
        return
    if "CONFIG_KSU_MANUAL_HOOK=y" in s:
        s = s.replace("CONFIG_KSU_MANUAL_HOOK=y", "CONFIG_KSU_SUSFS=y")
        WORKFLOW.write_text(s)
        print("workflow file updated (for future runs)")


if __name__ == "__main__":
    if not DEFCONFIG.exists():
        fail("patakbuhin sa root ng kernel tree (walang %s)" % DEFCONFIG)
    fixup_workflow()
    patch_defconfig()
    cleanup_apply_hooks_blocks()
    fixup_namei_pre()
    pfile = fetch_sources()
    apply_patch(pfile)
    fixup_su_compat_key()
    fixup_cmdline()
    add_baka_stubs()
    print("ALL SUSFS STEPS APPLIED")
