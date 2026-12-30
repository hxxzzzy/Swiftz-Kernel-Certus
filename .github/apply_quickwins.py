#!/usr/bin/env python3
"""Swiftz quick wins — one script, runs at build time in CI.

Run from the kernel tree root:  python3 .github/apply_quickwins.py

Edits are build-tree only; nothing here needs to be committed to the branch.
Idempotent: safe to run on every build.

Sections:
  1. Quick-win defconfig block: TUN, SquashFS(+XZ), zstd zram, zram writeback,
     seccomp, netfilter/iptables + TPROXY + socket match, tc + BBR plumbing.
  2. zram default compressor -> zstd when CRYPTO_ZSTD is enabled (lzo fallback).
  3. Remove the dead CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM line from the workflow.
  4. MTK GED KPI: make sure the -DMTK_GED_KPI / -DGED_KPI_CPU_BOOST /
     -DGED_KPI_MET_DEBUG flags are always set for mt6765 (they are enabled by
     the Makefile platform filter already; this pins them unconditionally).
  5. Print the ROM-side items that are NOT kernel switches (SF backpressure).

Exit non-zero if a pattern is missing so a broken tree fails the build.
"""
import re
import sys
from pathlib import Path

DEFCONFIG = Path("arch/arm64/configs/certus_defconfig")
ZRAM_DRV = Path("drivers/block/zram/zram_drv.c")
WORKFLOW = Path(".github/workflows/compare.yml")
GED_MAKEFILE = Path("drivers/misc/mediatek/gpu/ged/Makefile")

MARK = "# --- Swiftz: capability + low-RAM quick wins ---"
BLOCK = MARK + """
CONFIG_TUN=y
CONFIG_SQUASHFS=y
CONFIG_SQUASHFS_XZ=y
CONFIG_XZ_DEC=y
CONFIG_CRYPTO_ZSTD=y
CONFIG_ZRAM_WRITEBACK=y
CONFIG_SECCOMP=y
CONFIG_NETFILTER=y
CONFIG_NETFILTER_XTABLES=y
CONFIG_NF_CONNTRACK=y
CONFIG_IP_NF_IPTABLES=y
CONFIG_IP_NF_MANGLE=y
CONFIG_IP_NF_FILTER=y
CONFIG_NETFILTER_XT_TARGET_TPROXY=y
CONFIG_NETFILTER_XT_MATCH_SOCKET=y
CONFIG_NETFILTER_XT_MARK=y
CONFIG_NETFILTER_XT_MATCH_MARK=y
CONFIG_NET_SCHED=y
CONFIG_TCP_CONG_ADVANCED=y
CONFIG_NET_SCH_FQ_CODEL=y
"""

EXPECT = [
    "TUN", "SQUASHFS", "SQUASHFS_XZ", "XZ_DEC", "CRYPTO_ZSTD",
    "ZRAM_WRITEBACK", "SECCOMP", "NETFILTER", "NETFILTER_XTABLES",
    "NF_CONNTRACK", "IP_NF_IPTABLES", "IP_NF_MANGLE", "IP_NF_FILTER",
    "NETFILTER_XT_TARGET_TPROXY", "NETFILTER_XT_MATCH_SOCKET",
    "NETFILTER_XT_MARK", "NETFILTER_XT_MATCH_MARK", "NET_SCHED",
    "TCP_CONG_ADVANCED", "NET_SCH_FQ_CODEL",
]


def fail(msg):
    print("QUICKWINS FAILED: " + msg, file=sys.stderr)
    sys.exit(1)


def patch_defconfig():
    s = DEFCONFIG.read_text()
    # Drop any old copy of our block so re-runs are idempotent.
    if MARK in s:
        s = s[:s.index(MARK)].rstrip() + "\n"
    # Drop the dead option if someone put it in the defconfig by hand.
    s = re.sub(r"^CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM=.*\n", "", s, flags=re.M)
    s = s.rstrip() + "\n\n" + BLOCK
    DEFCONFIG.write_text(s)
    print("defconfig: quick-win block appended (%d options)" % len(EXPECT))


def patch_zram():
    s = ZRAM_DRV.read_text()
    old = 'static const char *default_compressor = "lzo";'
    new = (
        'static const char *default_compressor =\n'
        '#if IS_ENABLED(CONFIG_CRYPTO_ZSTD)\n'
        '\t"zstd";\n'
        '#else\n'
        '\t"lzo";\n'
        '#endif\n'
    )
    if "IS_ENABLED(CONFIG_CRYPTO_ZSTD)" in s:
        print("zram: default compressor already patched")
        return
    if s.count(old) != 1:
        fail("zram default_compressor pattern found %d times" % s.count(old))
    ZRAM_DRV.write_text(s.replace(old, new))
    print("zram: default compressor is zstd when CRYPTO_ZSTD is on")


def patch_workflow():
    if not WORKFLOW.exists():
        print("workflow: %s not found, skipped" % WORKFLOW)
        return
    s = WORKFLOW.read_text()
    n = len(re.findall(r"^\s*CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM=.*\n", s, flags=re.M))
    if n:
        s = re.sub(r"^\s*CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM=.*\n", "", s, flags=re.M)
        WORKFLOW.write_text(s)
        print("workflow: removed %d dead CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM line(s)" % n)
    else:
        print("workflow: no dead zram line found")


def patch_ged_kpi():
    """Pin MTK GED KPI flags on so the mt6765 platform filter can never drop them."""
    if not GED_MAKEFILE.exists():
        print("ged: %s not found, skipped" % GED_MAKEFILE)
        return
    s = GED_MAKEFILE.read_text()
    if "-DMTK_GED_KPI" not in s:
        fail("ged Makefile is not the expected mt6765 one (no MTK_GED_KPI block)")
    tail = "# --- Swiftz: GED KPI pinned on for mt6765 ---\n" \
           "ccflags-y += -DMTK_GED_KPI -DGED_KPI_CPU_BOOST -DGED_KPI_MET_DEBUG\n"
    if "Swiftz: GED KPI pinned on" in s:
        print("ged: KPI flags already pinned")
        return
    GED_MAKEFILE.write_text(s.rstrip() + "\n\n" + tail)
    print("ged: MTK_GED_KPI / GED_KPI_CPU_BOOST / GED_KPI_MET_DEBUG pinned on")


def print_rom_notes():
    print("""
NOTE — not kernel switches (ROM-side, set in the device tree / build.prop):
  - SF GL backpressure:  debug.sf.enable_gl_backpressure=0
  - SF HWC backpressure: SurfaceFlinger/HWC HAL side, not a kernel config
  - rotation pref hint:  perf HAL / MTK framework, not in this kernel
  Kernel-side GED knobs that exist (module_param, tunable at runtime):
    is_GED_KPI_enabled, enable_cpu_boost, enable_gpu_boost, gx_game_mode
""")


if __name__ == "__main__":
    patch_defconfig()
    patch_zram()
    patch_workflow()
    patch_ged_kpi()
    print_rom_notes()
    print("ALL QUICK WINS APPLIED")
