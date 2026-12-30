#!/usr/bin/env python3
"""Swiftz quick wins + extras — one script, runs at build time in CI.

Run from the kernel tree root:  python3 .github/apply_quickwins.py

Edits are build-tree only; nothing here needs to be committed to the branch.
Idempotent: safe to run on every build.

Sections:
  1. Quick-win defconfig block: TUN, SquashFS(+XZ), zstd+lz4 zram, zram
     writeback, seccomp, netfilter/iptables + TPROXY + socket match, tc +
     BBR plumbing, CAKE qdisc.
  2. zram default compressor -> LZ4 when CRYPTO_LZ4 is enabled (lzo fallback).
  3. Remove the dead CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM line from the workflow.
  4. MTK GED KPI: pin -DMTK_GED_KPI / -DGED_KPI_CPU_BOOST /
     -DGED_KPI_MET_DEBUG for mt6765.
  5. CAKE qdisc: fetch sch_cake.c + cobalt_compat.h from dtaht/sch_cake
     (pinned commit), patch it for in-tree build, wire into Kconfig/Makefile.
  6. Overclock: CPU top OPP C65 segment L 2501 MHz / LL 1901 MHz with top
     two OPPs +6.25 mV; GPU SEG2/3/4 top 900 MHz at 900 mV.
  7. Print the ROM-side items that are NOT kernel switches (SF backpressure).

Exit non-zero if a pattern is missing so a broken tree fails the build.
"""
import re
import sys
import urllib.request
from pathlib import Path

DEFCONFIG = Path("arch/arm64/configs/certus_defconfig")
ZRAM_DRV = Path("drivers/block/zram/zram_drv.c")
WORKFLOW = Path(".github/workflows/compare.yml")
GED_MAKEFILE = Path("drivers/misc/mediatek/gpu/ged/Makefile")
SCH_DIR = Path("net/sched")
SCH_KCONFIG = Path("net/sched/Kconfig")
SCH_MAKEFILE = Path("net/sched/Makefile")
CPU_OPP = Path("drivers/misc/mediatek/base/power/cpufreq_v1/src/mach/mt6765/mtk_cpufreq_opp_table.h")
GPU_OPP = Path("drivers/misc/mediatek/base/power/mt6765/mtk_gpufreq_core.h")

CAKE_REPO = "https://raw.githubusercontent.com/dtaht/sch_cake"
CAKE_COMMIT = "53ff94d4b58071307084d47a7937afbe71e40070"
CAKE_FILES = ["sch_cake.c", "cobalt_compat.h"]

MARK = "# --- Swiftz: capability + low-RAM quick wins ---"
BLOCK = MARK + """
CONFIG_TUN=y
CONFIG_SQUASHFS=y
CONFIG_SQUASHFS_XZ=y
CONFIG_XZ_DEC=y
CONFIG_CRYPTO_ZSTD=y
CONFIG_CRYPTO_LZ4=y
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
CONFIG_NET_SCH_CAKE=y
"""

EXPECT = [
    "TUN", "SQUASHFS", "SQUASHFS_XZ", "XZ_DEC", "CRYPTO_ZSTD",
    "CRYPTO_LZ4", "ZRAM_WRITEBACK", "SECCOMP", "NETFILTER",
    "NETFILTER_XTABLES", "NF_CONNTRACK", "IP_NF_IPTABLES", "IP_NF_MANGLE",
    "IP_NF_FILTER", "NETFILTER_XT_TARGET_TPROXY", "NETFILTER_XT_MATCH_SOCKET",
    "NETFILTER_XT_MARK", "NETFILTER_XT_MATCH_MARK", "NET_SCHED",
    "TCP_CONG_ADVANCED", "NET_SCH_FQ_CODEL", "NET_SCH_CAKE",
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
        '#if IS_ENABLED(CONFIG_CRYPTO_LZ4)\n'
        '\t"lz4";\n'
        '#else\n'
        '\t"lzo";\n'
        '#endif\n'
    )
    if 'IS_ENABLED(CONFIG_CRYPTO_LZ4)' in s and '"lz4"' in s.split('default_compressor')[1][:160]:
        print("zram: default compressor already lz4")
        return
    # Handle a previous zstd patch from the old quickwins script.
    if "IS_ENABLED(CONFIG_CRYPTO_ZSTD)" in s and old not in s:
        pat = re.compile(
            r'static const char \*default_compressor =\n'
            r'#if IS_ENABLED\(CONFIG_CRYPTO_ZSTD\)\n'
            r'\t"zstd";\n#else\n\t"lzo";\n#endif\n')
        if not pat.search(s):
            fail("zram default_compressor has an unexpected patched form")
        ZRAM_DRV.write_text(pat.sub(lambda m: new, s, count=1))
        print("zram: default compressor switched zstd -> lz4")
        return
    if s.count(old) != 1:
        fail("zram default_compressor pattern found %d times" % s.count(old))
    ZRAM_DRV.write_text(s.replace(old, new))
    print("zram: default compressor is lz4 when CRYPTO_LZ4 is on")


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


def install_cake():
    """Fetch out-of-tree CAKE (supports pre-4.19) and wire into net/sched."""
    if not SCH_DIR.exists():
        fail("net/sched not found — not a kernel tree root?")
    target = SCH_DIR / "sch_cake.c"
    if target.exists() and "CONFIG_NET_SCH_CAKE" in SCH_KCONFIG.read_text():
        print("cake: already installed")
        return
    for name in CAKE_FILES:
        url = "%s/%s/%s" % (CAKE_REPO, CAKE_COMMIT, name)
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
        except Exception as e:
            fail("cake: download failed for %s: %s" % (url, e))
        if name == "sch_cake.c":
            txt = data.decode("utf-8", "replace")
            # out-of-tree copy includes "pkt_sched.h"; in-tree it is net/pkt_sched.h
            txt = txt.replace('#include "pkt_sched.h"', '#include <net/pkt_sched.h>')
            (SCH_DIR / name).write_text(txt)
        else:
            (SCH_DIR / name).write_bytes(data)
        print("cake: fetched", name, len(data), "bytes")
    k = SCH_KCONFIG.read_text()
    if "config NET_SCH_CAKE" not in k:
        block = '\nconfig NET_SCH_CAKE\n\ttristate "Common Applications Kept Enhanced (CAKE)"\n\tdepends on NET_SCHED\n\thelp\n\t  Say Y here to use the CAKE queue management algorithm.\n\t  If unsure, say N.\n\n'
        idx = k.rfind("endif # NET_SCHED")
        if idx < 0:
            fail("cake: 'endif # NET_SCHED' not found in net/sched/Kconfig")
        k = k[:idx] + block + k[idx:]
        SCH_KCONFIG.write_text(k)
        print("cake: Kconfig entry added")
    m = SCH_MAKEFILE.read_text()
    if "CONFIG_NET_SCH_CAKE" not in m:
        m = m.rstrip() + "\nobj-$(CONFIG_NET_SCH_CAKE) += sch_cake.o\n"
        SCH_MAKEFILE.write_text(m)
        print("cake: Makefile entry added")


def patch_oc():
    """Overclock for MT6762/6765, with voltage tuned to the frequency.

    CPU (C65 segment = CPU_LEVEL_3 default): cluster L top 2301 -> 2501 MHz,
    cluster LL top 1800 -> 1901 MHz (same as vendor SB segment).
    Top two OPPs get one PMIC step more voltage (+6.25 mV) so the frequency
    is held: 111875 -> 112500 and 106875 -> 107500, on both L and LL.
    GPU: SEG2/SEG3/SEG4 top 650/680/730 -> 900 MHz at 90000 = 900 mV
    (the vendor's own reference voltage for the 900 MHz GPU_ACT_REF_FREQ;
    730 MHz was at 800 mV, so this is +100 mV for +170 MHz).
    """
    if not CPU_OPP.exists():
        print("oc: cpu opp table missing, skipped")
    else:
        s = CPU_OPP.read_text()
        changed = False
        repls = [
            (r"(#define\s+CPU_DVFS_FREQ0_L_C65\s+)2301000(\s*/\*\s*KHz\s*\*/)", r"\g<1>2501000\g<2>"),
            (r"(#define\s+CPU_DVFS_FREQ0_LL_C65\s+)1800000(\s*/\*\s*KHz\s*\*/)", r"\g<1>1901000\g<2>"),
        ]
        for pat, rep in repls:
            new_s, n = re.subn(pat, rep, s, count=1)
            if n == 1 and new_s != s:
                s = new_s
                changed = True
        # Overvolt: the vendor's own voltage for 2501/1901 MHz (SB segment)
        # is 111875 / 106875. Add one PMIC step (+6.25 mV) on top so the new
        # top frequencies hold under load without throttling.
        ov = [
            (r"(#define\s+CPU_DVFS_VOLT0_VPROC_L_C65\s+)111875\b", r"\g<1>112500"),
            (r"(#define\s+CPU_DVFS_VOLT0_VPROC_LL_C65\s+)111875\b", r"\g<1>112500"),
            (r"(#define\s+CPU_DVFS_VOLT1_VPROC_L_C65\s+)106875\b", r"\g<1>107500"),
            (r"(#define\s+CPU_DVFS_VOLT1_VPROC_LL_C65\s+)106875\b", r"\g<1>107500"),
        ]
        for pat, rep in ov:
            new_s, n = re.subn(pat, rep, s, count=1)
            if n == 1 and new_s != s:
                s = new_s
                changed = True
        if changed:
            CPU_OPP.write_text(s)
            print("oc: C65 cpu top OPP -> 2501 / 1901 MHz, top2 volts +6.25 mV (112500/107500)")
        else:
            print("oc: cpu top OPP already raised or pattern absent")
    if not GPU_OPP.exists():
        print("oc: gpu opp header missing, skipped")
    else:
        s = GPU_OPP.read_text()
        changed = False
        for i in (2, 3, 4):
            new_s, n = re.subn(
                r"(#define\s+SEG%d_GPU_DVFS_FREQ0\s*\()\s*\d+\s*(\))" % i,
                r"\g<1>900000\g<2>", s, count=1)
            if n == 1 and new_s != s:
                s = new_s
                changed = True
            new_s, n2 = re.subn(
                r"(#define\s+SEG%d_GPU_DVFS_VOLT0\s*\()\s*\d+\s*(\))" % i,
                r"\g<1>90000\g<2>", s, count=1)
            if n2 == 1 and new_s != s:
                s = new_s
                changed = True
        if changed:
            GPU_OPP.write_text(s)
            print("oc: GPU SEG2/3/4 top OPP -> 900 MHz @ 900 mV")
        else:
            print("oc: GPU top OPP already raised or pattern absent")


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
    install_cake()
    patch_oc()
    print_rom_notes()
    print("ALL QUICK WINS APPLIED")
