#!/usr/bin/env python3
"""Swiftz quick wins + extras, runs at build time in CI.

Run from the kernel tree root:  python3 .github/apply_quickwins.py
Build-tree only; safe to run on every build.
"""
import sys
import urllib.request
from pathlib import Path

NL = chr(10)
TAB = chr(9)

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

MARK = "# --- Swiftz: capability + low-RAM quick wins ---"
BLOCK_LINES = [
    MARK,
    "CONFIG_TUN=y",
    "CONFIG_SQUASHFS=y",
    "CONFIG_SQUASHFS_XZ=y",
    "CONFIG_XZ_DEC=y",
    "CONFIG_CRYPTO_ZSTD=y",
    "CONFIG_CRYPTO_LZ4=y",
    "CONFIG_ZRAM_WRITEBACK=y",
    "CONFIG_SECCOMP=y",
    "CONFIG_NETFILTER=y",
    "CONFIG_NETFILTER_XTABLES=y",
    "CONFIG_NF_CONNTRACK=y",
    "CONFIG_IP_NF_IPTABLES=y",
    "CONFIG_IP_NF_MANGLE=y",
    "CONFIG_IP_NF_FILTER=y",
    "CONFIG_NETFILTER_XT_TARGET_TPROXY=y",
    "CONFIG_NETFILTER_XT_MATCH_SOCKET=y",
    "CONFIG_NETFILTER_XT_MARK=y",
    "CONFIG_NETFILTER_XT_MATCH_MARK=y",
    "CONFIG_NET_SCHED=y",
    "CONFIG_TCP_CONG_ADVANCED=y",
    "CONFIG_NET_SCH_FQ_CODEL=y",
    "CONFIG_NET_SCH_CAKE=y",
]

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
#define TCA_CAKE_MAX (__TCA_CAKE_MAX - 1)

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

KCONFIG_BLOCK = """
config NET_SCH_CAKE
    tristate "Common Applications Kept Enhanced (CAKE)"
    depends on NET_SCHED
    help
      Say Y here to use the CAKE queue management algorithm.
      If unsure, say N.

"""

def fail(msg):
    print("QUICKWINS FAILED: " + msg, file=sys.stderr)
    sys.exit(1)

def patch_defconfig():
    s = DEFCONFIG.read_text()
    idx = s.find(MARK)
    if idx >= 0:
        s = s[:idx]
    out = []
    for line in s.splitlines():
        if line.strip().startswith("CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM="):
            continue
        out.append(line)
    s = NL.join(out).rstrip() + NL + NL + NL.join(BLOCK_LINES) + NL
    DEFCONFIG.write_text(s)
    print("defconfig: quick-win block appended")

def patch_zram():
    s = ZRAM_DRV.read_text()
    old = 'static const char *default_compressor = "lzo";'
    new = NL.join([
        "static const char *default_compressor =",
        "#if IS_ENABLED(CONFIG_CRYPTO_LZ4)",
        TAB + '"lz4";',
        "#else",
        TAB + '"lzo";',
        "#endif",
    ]) + NL
    start = s.find("default_compressor")
    if start >= 0 and "IS_ENABLED(CONFIG_CRYPTO_LZ4)" in s and '"lz4"' in s[start:start+220]:
        print("zram: default compressor already lz4")
        return
    if "IS_ENABLED(CONFIG_CRYPTO_ZSTD)" in s:
        st = s.find("static const char *default_compressor")
        if st < 0:
            fail("zram pattern missing")
        en = s.find("#endif", st)
        if en < 0:
            fail("zram endif missing")
        en = s.find(NL, en)
        if en < 0:
            fail("zram endif line missing")
        en = en + 1
        ZRAM_DRV.write_text(s[:st] + new + s[en:])
        print("zram: default compressor switched zstd -> lz4")
        return
    if s.count(old) != 1:
        fail("zram default_compressor pattern count " + str(s.count(old)))
    ZRAM_DRV.write_text(s.replace(old, new))
    print("zram: default compressor is lz4 when CRYPTO_LZ4 is on")

def patch_workflow():
    if not WORKFLOW.exists():
        print("workflow: missing, skipped")
        return
    s = WORKFLOW.read_text()
    out = []
    removed = 0
    for line in s.splitlines(True):
        if line.strip().startswith("CONFIG_ZRAM_DEFAULT_COMP_ALGORITHM="):
            removed += 1
            continue
        out.append(line)
    if removed:
        WORKFLOW.write_text("".join(out))
        print("workflow: removed dead zram lines " + str(removed))
    else:
        print("workflow: no dead zram line found")

def patch_ged_kpi():
    if not GED_MAKEFILE.exists():
        print("ged: missing, skipped")
        return
    s = GED_MAKEFILE.read_text()
    if "-DMTK_GED_KPI" not in s:
        fail("ged Makefile has no MTK_GED_KPI block")
    if "Swiftz: GED KPI pinned on" in s:
        print("ged: KPI flags already pinned")
        return
    tail = NL.join([
        "# --- Swiftz: GED KPI pinned on for mt6765 ---",
        "ccflags-y += -DMTK_GED_KPI -DGED_KPI_CPU_BOOST -DGED_KPI_MET_DEBUG",
    ])
    GED_MAKEFILE.write_text(s.rstrip() + NL + NL + tail + NL)
    print("ged: KPI flags pinned on")

def inject_cake_uapi():
    if not PKT_SCHED_UAPI.exists():
        fail("uapi pkt_sched.h missing")
    t = PKT_SCHED_UAPI.read_text()
    if "TCA_CAKE_MAX" in t or CAKE_UAPI_MARK in t:
        print("cake: UAPI header already has CAKE")
        return
    lines = t.splitlines()
    last = -1
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() == "#endif":
            last = i
            break
    if last < 0:
        fail("uapi pkt_sched.h has no #endif")
    new_lines = lines[:last] + [""] + CAKE_UAPI.strip().splitlines() + [""] + lines[last:]
    PKT_SCHED_UAPI.write_text(NL.join(new_lines) + NL)
    print("cake: CAKE UAPI block added to uapi pkt_sched.h")

def install_cake():
    if not SCH_DIR.exists():
        fail("net/sched not found - not a kernel tree root?")
    target = SCH_DIR / "sch_cake.c"
    if target.exists() and "CONFIG_NET_SCH_CAKE" in SCH_KCONFIG.read_text():
        print("cake: already installed")
        inject_cake_uapi()
        return
    for name in CAKE_FILES:
        url = CAKE_REPO + "/" + CAKE_COMMIT + "/" + name
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
        except Exception as e:
            fail("cake download failed for " + name + ": " + str(e))
        if name == "sch_cake.c":
            txt = data.decode("utf-8", "replace")
            txt = txt.replace('#include "pkt_sched.h"', "#include <net/pkt_sched.h>")
            (SCH_DIR / name).write_text(txt)
        else:
            (SCH_DIR / name).write_bytes(data)
        print("cake: fetched " + name + " " + str(len(data)) + " bytes")
    inject_cake_uapi()
    k = SCH_KCONFIG.read_text()
    if "config NET_SCH_CAKE" not in k:
        idx = k.rfind("endif # NET_SCHED")
        if idx < 0:
            fail("net/sched/Kconfig has no endif # NET_SCHED")
        k = k[:idx] + NL + KCONFIG_BLOCK + k[idx:]
        SCH_KCONFIG.write_text(k)
        print("cake: Kconfig entry added")
    m = SCH_MAKEFILE.read_text()
    if "CONFIG_NET_SCH_CAKE" not in m:
        m = m.rstrip() + NL + "obj-$(CONFIG_NET_SCH_CAKE) += sch_cake.o" + NL
        SCH_MAKEFILE.write_text(m)
        print("cake: Makefile entry added")

def patch_oc():
    if not CPU_OPP.exists():
        print("oc: cpu opp table missing, skipped")
    else:
        lines = CPU_OPP.read_text().splitlines(True)
        cpu_map = [
            ("CPU_DVFS_FREQ0_L_C65", "2301000", "2501000"),
            ("CPU_DVFS_FREQ0_LL_C65", "1800000", "1901000"),
            ("CPU_DVFS_VOLT0_VPROC_L_C65", "111875", "112500"),
            ("CPU_DVFS_VOLT0_VPROC_LL_C65", "111875", "112500"),
            ("CPU_DVFS_VOLT1_VPROC_L_C65", "106875", "107500"),
            ("CPU_DVFS_VOLT1_VPROC_LL_C65", "106875", "107500"),
        ]
        changed = False
        out = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 3 and parts[0] == "#define":
                for name, old, new in cpu_map:
                    if parts[1] == name and parts[2] == old:
                        line = line.replace(old, new, 1)
                        changed = True
                        break
            out.append(line)
        if changed:
            CPU_OPP.write_text("".join(out))
            print("oc: C65 cpu top OPP -> 2501 / 1901 MHz, volts 112500/107500")
        else:
            print("oc: cpu top OPP already raised or pattern absent")
    if not GPU_OPP.exists():
        print("oc: gpu opp header missing, skipped")
    else:
        lines = GPU_OPP.read_text().splitlines(True)
        changed = False
        out = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 3 and parts[0] == "#define":
                name = parts[1]
                new_val = None
                if name in ("SEG2_GPU_DVFS_FREQ0", "SEG3_GPU_DVFS_FREQ0", "SEG4_GPU_DVFS_FREQ0"):
                    new_val = "900000"
                elif name in ("SEG2_GPU_DVFS_VOLT0", "SEG3_GPU_DVFS_VOLT0", "SEG4_GPU_DVFS_VOLT0"):
                    new_val = "90000"
                if new_val is not None:
                    a = line.find("(")
                    b = line.find(")", a + 1)
                    if a > 0 and b > a:
                        inside = line[a + 1:b].strip()
                        if inside.isdigit() and inside != new_val:
                            line = line[:a + 1] + new_val + line[b:]
                            changed = True
            out.append(line)
        if changed:
            GPU_OPP.write_text("".join(out))
            print("oc: GPU SEG2/3/4 top OPP -> 900 MHz @ 900 mV")
        else:
            print("oc: GPU top OPP already raised or pattern absent")

def print_rom_notes():
    notes = [
        "NOTE - not kernel switches (ROM-side, build.prop / device tree):",
        "  - SF GL backpressure: debug.sf.enable_gl_backpressure=0",
        "  - SF HWC backpressure: SurfaceFlinger/HWC HAL, not kernel config",
        "  - rotation pref hint: perf HAL / MTK framework, not kernel",
        "  Kernel GED module params: is_GED_KPI_enabled, enable_cpu_boost, enable_gpu_boost, gx_game_mode",
    ]
    print(NL.join(notes))

if __name__ == "__main__":
    patch_defconfig()
    patch_zram()
    patch_workflow()
    patch_ged_kpi()
    install_cake()
    patch_oc()
    print_rom_notes()
    print("ALL QUICK WINS APPLIED")
