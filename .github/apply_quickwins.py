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
     (pinned commit), patch the include for in-tree build, add the CAKE
     UAPI enums to include/uapi/linux/pkt_sched.h, wire into Kconfig/Makefile.
  6. Overclock: CPU cluster L/LL top OPP on the C65 segment -> 2501 / 1901 MHz
     with +6.25 mV on the top two OPPs (112500/107500), GPU SEG2/3/4 top OPP
     -> 900 MHz @ 900 mV. 400 MHz OPP untouched, no undervolt.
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
PKT_SCHED_UAPI = Path("include/uapi/linux/pkt_sched.h")
CPU_OPP = Path("drivers/misc/mediatek/base/power/cpufreq_v1/src/mach/mt6765/mtk_cpufreq_opp_table.h")
GPU_OPP = Path("drivers/misc/mediatek/base/power/mt6765/mtk_gpufreq_core.h")

CAKE_REPO = "https://raw.githubusercontent.com/dtaht/sch_cake"
CAKE_COMMIT = "53ff94d4b58071307084d47a7937afbe71e40070"
CAKE_FILES = ["sch_cake.c", "cobalt_compat.h"]

CAKE_UAPI_MARK = "/* --- Swiftz: CAKE UAPI (from dtaht/sch_cake) --- */"
CAKE_UAPI = """
/* --- Swiftz: CAKE UAPI (from dtaht/sch_cake) --- */
#ifndef __SWIFTZ_CAKE_UAPI
#define __SWIFTZ_CAKE_UAPI
/* CAKE */
enum {
	TCA_CAKE_UNSPEC,
	TCA_CAKE_PAD,
	TCA_CAKE_BASE_RATE64,
	TCA_CAKE_DIFFSERV_MODE,
	TCA_CAKE_ATM,
	TCA_CAKE_FLOW_MODE,
	TCA_CAKE_OVERHEAD,
	TCA_CAKE_RTT,
	TCA_CAKE_TARGET,
	TCA_CAKE_AUTORATE,
	TCA_CAKE_MEMORY,
	TCA_CAKE_NAT,
	TCA_CAKE_RAW,
	TCA_CAKE_WASH,
	TCA_CAKE_MPU,
	TCA_CAKE_INGRESS,
	TCA_CAKE_ACK_FILTER,
	TCA_CAKE_SPLIT_GSO,
	TCA_CAKE_FWMARK,
	__TCA_CAKE_MAX
};
#define TCA_CAKE_MAX	(__TCA_CAKE_MAX - 1)

enum {
	__TCA_CAKE_STATS_INVALID,
	TCA_CAKE_STATS_PAD,
	TCA_CAKE_STATS_CAPACITY_ESTIMATE64,
	TCA_CAKE_STATS_MEMORY_LIMIT,
	TCA_CAKE_STATS_MEMORY_USED,
	TCA_CAKE_STATS_AVG_NETOFF,
	TCA_CAKE_STATS_MIN_NETLEN,
	TCA_CAKE_STATS_MAX_NETLEN,
	TCA_CAKE_STATS_MIN_ADJLEN,
	TCA_CAKE_STATS_MAX_ADJLEN,
	TCA_CAKE_STATS_TIN_STATS,
	TCA_CAKE_STATS_DEFICIT,
	TCA_CAKE_STATS_COBALT_COUNT,
	TCA_CAKE_STATS_DROPPING,
	TCA_CAKE_STATS_DROP_NEXT_US,
	TCA_CAKE_STATS_P_DROP,
	TCA_CAKE_STATS_BLUE_TIMER_US,
	__TCA_CAKE_STATS_MAX
};
#define TCA_CAKE_STATS_MAX (__TCA_CAKE_STATS_MAX - 1)

enum {
	__TCA_CAKE_TIN_STATS_INVALID,
	TCA_CAKE_TIN_STATS_PAD,
	TCA_CAKE_TIN_STATS_SENT_PACKETS,
	TCA_CAKE_TIN_STATS_SENT_BYTES64,
	TCA_CAKE_TIN_STATS_DROPPED_PACKETS,
	TCA_CAKE_TIN_STATS_DROPPED_BYTES64,
	TCA_CAKE_TIN_STATS_ACKS_DROPPED_PACKETS,
	TCA_CAKE_TIN_STATS_ACKS_DROPPED_BYTES64,
	TCA_CAKE_TIN_STATS_ECN_MARKED_PACKETS,
	TCA_CAKE_TIN_STATS_ECN_MARKED_BYTES64,
	TCA_CAKE_TIN_STATS_BACKLOG_PACKETS,
	TCA_CAKE_TIN_STATS_BACKLOG_BYTES,
	TCA_CAKE_TIN_STATS_THRESHOLD_RATE64,
	TCA_CAKE_TIN_STATS_TARGET_US,
	TCA_CAKE_TIN_STATS_INTERVAL_US,
	TCA_CAKE_TIN_STATS_WAY_INDIRECT_HITS,
	TCA_CAKE_TIN_STATS_WAY_MISSES,
	TCA_CAKE_TIN_STATS_WAY_COLLISIONS,
	TCA_CAKE_TIN_STATS_PEAK_DELAY_US,
	TCA_CAKE_TIN_STATS_AVG_DELAY_US,
	TCA_CAKE_TIN_STATS_BASE_DELAY_US,
	TCA_CAKE_TIN_STATS_SPARSE_FLOWS,
	TCA_CAKE_TIN_STATS_BULK_FLOWS,
	TCA_CAKE_TIN_STATS_UNRESPONSIVE_FLOWS,
	TCA_CAKE_TIN_STATS_MAX_SKBLEN,
	TCA_CAKE_TIN_STATS_FLOW_QUANTUM,
	__TCA_CAKE_TIN_STATS_MAX
};
#define TCA_CAKE_TIN_STATS_MAX (__TCA_CAKE_TIN_STATS_MAX - 1)
#define TC_CAKE_MAX_TINS (8)

enum {
	CAKE_FLOW_NONE = 0,
	CAKE_FLOW_SRC_IP,
	CAKE_FLOW_DST_IP,
	CAKE_FLOW_HOSTS,
	CAKE_FLOW_FLOWS,
	CAKE_FLOW_DUAL_SRC,
	CAKE_FLOW_DUAL_DST,
	CAKE_FLOW_TRIPLE,
	CAKE_FLOW_MAX,
};

enum {
	CAKE_DIFFSERV_DIFFSERV3 = 0,
	CAKE_DIFFSERV_DIFFSERV4,
	CAKE_DIFFSERV_DIFFSERV8,
	CAKE_DIFFSERV_BESTEFFORT,
	CAKE_DIFFSERV_PRECEDENCE,
	CAKE_DIFFSERV_MAX
};

enum {
	CAKE_ACK_NONE = 0,
	CAKE_ACK_FILTER,
	CAKE_ACK_AGGRESSIVE,
	CAKE_ACK_MAX
};

enum {
	CAKE_ATM_NONE = 0,
	CAKE_ATM_ATM,
	CAKE_ATM_PTM,
	CAKE_ATM_MAX
};
#endif
"""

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


def inject_cake_uapi():
    """Add the CAKE UAPI enums (TCA_CAKE_*, CAKE_*) to the kernel uapi header."""
    if not PKT_SCHED_UAPI.exists():
        fail("cake: %s not found" % PKT_SCHED_UAPI)
    t = PKT_SCHED_UAPI.read_text()
    if "TCA_CAKE_MAX" in t or CAKE_UAPI_MARK in t:
        print("cake: UAPI header already has CAKE")
        return
    end = t.rstrip()
    if not end.endswith("#endif"):
        fail("cake: uapi pkt_sched.h does not end with #endif")
    end = end[:-len("#endif")].rstrip()
    t = end + "\n\n" + CAKE_UAPI.strip() + "\n\n#endif\n"
    PKT_SCHED_UAPI.write_text(t)
    print("cake: CAKE UAPI block added to include/uapi/linux/pkt_sched.h")


def install_cake():
    """Fetch out-of-tree CAKE (supports pre-4.19) and wire into net/sched."""
    if not SCH_DIR.exists():
        fail("net/sched not found — not a kernel tree root?")
    target = SCH_DIR / "sch_cake.c"
    if target.exists() and "CONFIG_NET_SCH_CAKE" in SCH_KCONFIG.read_text():
        print("cake: already installed")
        inject_cake_uapi()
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
    inject_cake_uapi()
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
    """Overclock for MT6762/6765, reusing the same voltage for the new OPPs.

    CPU (C65 segment = CPU_LEVEL_3 default): cluster L top 2301 -> 2501 MHz,
    cluster LL top 1800 -> 1901 MHz (same as vendor SB segment, top voltage
    111875 = 1118.75 mV, unchanged).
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
            (r"(#define\s+CPU_DVFS_FREQ0_L_C65\s+)
