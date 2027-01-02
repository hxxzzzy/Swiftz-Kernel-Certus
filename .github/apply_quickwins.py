#!/usr/bin/env python3
"""Swiftz quick wins + extras, runs at build time in CI.

Run from the kernel tree root:  python3 .github/apply_quickwins.py
Build-tree only; safe to run on every build.
"""
import re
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

CPU_PV = CPU_OPP.with_name("mtk_cpufreq_opp_pv_table.h")
EEM = Path("drivers/misc/mediatek/base/power/eem_v2/mt6765/mtk_eem.c")
ATM = Path("drivers/misc/mediatek/thermal/common/coolers/mtk_cooler_atm.c")

# ---- overclock settings -------------------------------------------------
HYBRID = Path("drivers/misc/mediatek/base/power/cpufreq_v1/src/mtk_cpufreq_hybrid.c")
PLATFORM_H = Path("drivers/misc/mediatek/base/power/cpufreq_v1/src/mach/mt6765/mtk_cpufreq_platform.h")
CPUFREQ_MAIN = Path("drivers/misc/mediatek/base/power/cpufreq_v1/src/mtk_cpufreq_main.c")
PLATFORM_C = Path("drivers/misc/mediatek/base/power/cpufreq_v1/src/mach/mt6765/mtk_cpufreq_platform.c")
CPUFREQ_CORE = Path("drivers/cpufreq/cpufreq.c")
SCHEDPLUS = Path("kernel/sched/cpufreq_schedplus.c")
# (big cluster MHz, little cluster MHz) per chip segment (picked by efuse).
# If it bootloops or freezes, lower these (e.g. 2301, 1701).
CPU_OC = {seg: (2501, 1901) for seg in ("C62", "C62LY", "C62D", "C62DLY", "C65")}
# Overvolt stairs for the 4 new steps, top step first, in PMIC steps:
# volts = 0.51875 + 0.00625 * step  ->  1.169 / 1.156 / 1.144 / 1.131 V
# (stock top is 96 = 1.119 V)
OC_STAIR_PMIC = (104, 102, 100, 98)
MAX_CPU_PMIC = 106      # typo guard: 1.181 V
EEM_EXTRA_STEPS = 2     # +12.5 mV over the chip calibration, capped at 1.125 V
THROTTLE_TEMP = 95000   # milli-degC; adaptive throttling starts here

# True  = the kernel drives CPU DVFS, so vproc AND vsram_proc are ours.
# False = SSPM firmware drives it (previous behaviour; set this if it bootloops).
CPU_DVFS_IN_KERNEL = True
VSRAM_OC_MARGIN = 2500   # vsram = vproc + 25 mV on overclocked steps
MAX_VSRAM = 118750       # 1.1875 V (unit: 10 uV)
# Only used when CPU_DVFS_IN_KERNEL. SSPM frequency hopping stopped at
# 2126 MHz on the phone, so write the CPU PLL registers directly.
CPU_PLL_DIRECT = True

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

def sub_exact(text, pattern, repl, want, what):
    new, n = re.subn(pattern, repl, text, flags=re.M)
    if n != want:
        fail("oc: " + what + " matched " + str(n) + " times, expected " + str(want))
    return new

# Stair layout for the first 8 OPPs: 4 new overclocked steps, then 4 stock rows
# moved down with their own frequency AND voltage. OPP 8-15 stay stock.
KEPT_ROWS = (0, 2, 4, 6)
STAIR_MARK = "/* SWIFTZ_STAIRS */\n"
ROW = r"\{\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)\s*\}"
FP = r"FP\(\s*\d+,\s*\d+\s*\)"

def get_define(text, name):
    m = re.search(r"^#define\s+" + name + r"\s+(\d+)", text, flags=re.M)
    if not m:
        fail("oc: " + name + " not found")
    return int(m.group(1))

def replace_each(body, pattern, values):
    """Replace the i-th match of pattern with values[i] (None = keep)."""
    it = iter(values)
    def one(m):
        v = next(it, None)
        return m.group(0) if v is None else v
    return re.sub(pattern, one, body)

def patch_cpu_tables():
    # Kernel side table: used by cpufreq, EEM and PPM.
    opp = CPU_OPP.read_text()
    # SSPM side table: this is what actually programs the CPU clock.
    pv = CPU_PV.read_text()
    if STAIR_MARK in opp:
        print("oc: CPU stairs already applied")
        return
    n = len(OC_STAIR_PMIC)
    if max(OC_STAIR_PMIC) > MAX_CPU_PMIC or n + len(KEPT_ROWS) != 8:
        fail("oc: bad OC_STAIR_PMIC")
    for seg, targets in CPU_OC.items():
        name = seg.lower() + "Tbl"
        start = pv.find("int " + name + "[")
        end = pv.find("};", start)
        if start < 0 or end < 0:
            fail("oc: SSPM table " + name + " not found")
        body = pv[start:end]
        rows = re.findall(ROW, body)
        if len(rows) != 48:
            fail("oc: %s has %d rows, expected 48" % (name, len(rows)))
        new_rows = [None] * 48

        for base, cluster, mhz in ((0, "L", targets[0]), (16, "LL", targets[1])):
            tag = cluster + "_" + seg
            khz = [get_define(opp, "CPU_DVFS_FREQ%d_%s" % (i, tag)) for i in range(8)]
            volt = [get_define(opp, "CPU_DVFS_VOLT%d_VPROC_%s" % (i, tag))
                    for i in range(8)]
            stock = [tuple(int(x) for x in r) for r in rows[base:base + 8]]
            if [r[0] for r in stock] != [k // 1000 for k in khz]:
                fail("oc: kernel and SSPM tables disagree for " + tag)
            top = stock[0][0]
            if mhz < top + n:
                fail("oc: target must be above stock for " + tag)
            freqs = [mhz - (mhz - top) * i // n for i in range(n)]

            new_khz = [f * 1000 for f in freqs] + [khz[i] for i in KEPT_ROWS]
            new_volt = ([51875 + 625 * v for v in OC_STAIR_PMIC]
                        + [volt[i] for i in KEPT_ROWS])
            for i in range(8):
                for field, val in (("FREQ%d_%s" % (i, tag), new_khz[i]),
                                   ("VOLT%d_VPROC_%s" % (i, tag), new_volt[i])):
                    opp = sub_exact(
                        opp, r"^(#define\s+CPU_DVFS_" + field + r"\s+)\d+",
                        r"\g<1>" + str(val), 1, field)

            pv_new = [(f, v, 1, 1) for f, v in zip(freqs, OC_STAIR_PMIC)]
            pv_new += [stock[i] for i in KEPT_ROWS]
            new_rows[base:base + 8] = ["{ %d, %d, %d, %d }" % r for r in pv_new]

            # PLL divider list must move together with the frequencies.
            m = re.search(r"opp_tbl_method_" + tag + r"\[\] = \{(.*?)\};",
                          opp, flags=re.S)
            if not m:
                fail("oc: method table not found " + tag)
            fps = re.findall(FP, m.group(1))
            if len(fps) != 16:
                fail("oc: method table %s has %d entries" % (tag, len(fps)))
            new_fps = ["FP(1,\t1)"] * n + [fps[i] for i in KEPT_ROWS]
            opp = (opp[:m.start(1)] + replace_each(m.group(1), FP, new_fps)
                   + opp[m.end(1):])
            print("oc: %-6s %-2s stairs: %s MHz" % (
                seg, cluster, " ".join(str(k // 1000) for k in new_khz)))

        pv = pv[:start] + replace_each(body, ROW, new_rows) + pv[end:]
    CPU_OPP.write_text(STAIR_MARK + opp)
    CPU_PV.write_text(STAIR_MARK + pv)

def patch_hybrid():
    s = HYBRID.read_text()
    if "SWIFTZ_OC_STEPS" in s:
        print("oc: stair voltage lock already applied")
        return
    s = sub_exact(
        s, r"^(int cpuhvfs_update_volt\()",
        "#define SWIFTZ_OC_STEPS (%d)\n\\1" % len(OC_STAIR_PMIC),
        1, "hybrid define")
    s = sub_exact(
        s, r"^(\t\tindex = \(cluster_id \* 36\) \+ i;)$",
        "\t\t/* EEM must not replace the overvolt stairs */\n"
        "\t\tif (cluster_id != MT_CPU_DVFS_CCI && i < SWIFTZ_OC_STEPS)\n"
        "\t\t\tcontinue;\n\\1", 1, "hybrid voltage loop")
    HYBRID.write_text(s)
    print("oc: overvolt stairs locked in the SSPM table")

def patch_kernel_dvfs():
    """Move CPU DVFS from SSPM into the kernel so it sets vproc and vsram_proc."""
    plat = PLATFORM_H.read_text()
    if "SWIFTZ_VSRAM_CAP" in plat:
        print("dvfs: kernel CPU DVFS already applied")
        return
    top_volt = max(51875 + 625 * v for v in OC_STAIR_PMIC)
    if not top_volt <= MAX_VSRAM <= 131250:
        fail("dvfs: MAX_VSRAM out of range")

    plat = sub_exact(
        plat, r"^#define CONFIG_HYBRID_CPU_DVFS\s+1$",
        "/* Swiftz: CONFIG_HYBRID_CPU_DVFS off, the kernel drives the CPU */",
        1, "hybrid switch")
    plat = sub_exact(
        plat, r"^(#define MAX_VPROC_VOLT\s+)\d+$",
        r"\g<1>" + str(top_volt), 1, "vproc limit")
    # Stock steps keep the stock 1.12 V vsram limit; only OC steps go higher.
    plat = sub_exact(
        plat, r"^(#define MAX_VSRAM_VOLT\s+)\d+$",
        r"\g<1>" + str(MAX_VSRAM) + "\n"
        "#define SWIFTZ_VSRAM_CAP(v) ((v) > 112000 ? \\\n"
        "\t((v) + %d > MAX_VSRAM_VOLT ? MAX_VSRAM_VOLT : (v) + %d) : 112000)"
        % (VSRAM_OC_MARGIN, VSRAM_OC_MARGIN), 1, "vsram limit")

    main = CPUFREQ_MAIN.read_text()
    start = main.find("int set_cur_volt_wrapper(")
    end = main.find("_cpufreq_set_locked_cci(unsigned int", start)
    if start < 0 or end < 0:
        fail("dvfs: set_cur_volt_wrapper not found")
    body = main[start:end]
    body, n = re.subn(r"\bMAX_VSRAM_VOLT\b", "vsram_max", body)
    if n != 5:
        fail("dvfs: vsram limit uses " + str(n) + ", expected 5")
    body = sub_exact(
        body, r"^(\tunsigned int delay_us;)$",
        r"\1\n\tunsigned int vsram_max = SWIFTZ_VSRAM_CAP(volt);",
        1, "vsram variable")
    main = main[:start] + body + main[end:]
    # EEM must not replace the overvolt stairs.
    main = sub_exact(
        main, r"^(\t\tfor \(i = 0; i < p->nr_opp_tbl; i\+\+\))\n"
        r"(\t\t\tp->opp_tbl\[i\]\.cpufreq_volt =\n"
        r"\t\t\tvproc_p->buck_ops->transfer2volt\(\(\*volt_tbl\)\[i\]\);)$",
        r"\1 {\n"
        "\t\t\tif (p->id != MT_CPU_DVFS_CCI && i < %d)\n"
        "\t\t\t\tcontinue;\n" % len(OC_STAIR_PMIC) +
        r"\2\n\t\t}", 1, "EEM update loop")

    # The driver sleeps (mutex, regulator), so it is no longer "fast".
    core = CPUFREQ_CORE.read_text()
    core = sub_exact(
        core, r"^(bool cpufreq_driver_is_slow\(void\)\n\{\n)"
        r"#ifdef CONFIG_MTK_TINYSYS_SSPM_SUPPORT\n\treturn false;\n#else\n"
        r"(\treturn !\(cpufreq_driver->flags & CPUFREQ_DRIVER_FAST\);\n)#endif\n",
        r"\1\2", 1, "driver_is_slow")

    # schedplus: use the normal cpufreq path, not the SSPM one.
    sp = SCHEDPLUS.read_text()
    sp = sub_exact(
        sp, r"^(#define THROTTLE_NSEC\s.*)$",
        "/* Swiftz: CPU DVFS lives in the kernel */\n"
        "#undef CONFIG_MTK_TINYSYS_SSPM_SUPPORT\n\n\\1", 1, "schedplus switch")
    # This one is called with IRQs off, so hand the work to the kthread.
    sp = sub_exact(
        sp, r"^\tcpufreq_sched_try_driver_target\(cpu, NULL, freq_new, -1\);$",
        "\tif (cpufreq_driver_slow)\n"
        "\t\tirq_work_queue(&gd->irq_work);\n"
        "\telse\n"
        "\t\tcpufreq_sched_try_driver_target(cpu, NULL, freq_new, -1);",
        1, "schedplus fast path")

    PLATFORM_H.write_text(plat)
    CPUFREQ_MAIN.write_text(main)
    CPUFREQ_CORE.write_text(core)
    SCHEDPLUS.write_text(sp)
    print("dvfs: kernel CPU DVFS on, vproc max %d, vsram_proc max %d (x10 uV)"
          % (top_volt, MAX_VSRAM))

def patch_cpu_pll():
    text = PLATFORM_C.read_text()
    if "Swiftz: direct PLL write" in text:
        print("pll: direct write already applied")
        return
    text = sub_exact(
        text, r"^(static void adjust_freq_hopping\(struct pll_ctrl_t \*pll_p, "
        r"unsigned int dds\)\n\{\n)#ifdef CONFIG_MTK_FREQ_HOPPING\n"
        r"\tmt_dfs_armpll\(pll_p->hopping_id, dds\);\n#endif\n",
        r"\1"
        "\t/* Swiftz: direct PLL write, as the non-hopping path does */\n"
        "\tunsigned int val;\n\n"
        "\tval = cpufreq_read(pll_p->armpll_addr) & ~(_BITMASK_(21:0));\n"
        "\tval |= _GET_BITS_VAL_(21:0, dds);\n"
        "\tcpufreq_write(pll_p->armpll_addr, val | _BIT_(31) /* CHG */);\n"
        "\tudelay(PLL_SETTLE_TIME);\n", 1, "cpu pll write")
    PLATFORM_C.write_text(text)
    print("pll: CPU PLLs written directly (no SSPM hopping)")

def patch_eem():
    s = EEM.read_text()
    if "SWIFTZ_EEM_OFFSET" in s:
        print("oc: EEM offset already applied")
        return
    s = sub_exact(
        s, r"^(#define MARGIN_ADD_OFF.*)$",
        r"\g<1>\n#define SWIFTZ_EEM_OFFSET (" + str(EEM_EXTRA_STEPS) + ")",
        1, "EEM define")
    # L and LL clusters only; the result is still clamped to VMAX (1.125 V).
    s = sub_exact(
        s, r"(det->volt_offset \+\s*\n\s*low_temp_offset)\),",
        r"\g<1> + SWIFTZ_EEM_OFFSET),", 2, "EEM L/LL voltage")
    EEM.write_text(s)
    print("oc: EEM L/LL +%d steps (x6.25 mV)" % EEM_EXTRA_STEPS)

def patch_thermal():
    s = ATM.read_text()
    if "SWIFTZ_THROTTLE_TEMP" in s:
        print("thermal: already applied")
        return
    s = sub_exact(
        s, r"^(static int TARGET_TJ = \d+;)$",
        r"\g<1>\n#define SWIFTZ_THROTTLE_TEMP (" + str(THROTTLE_TEMP) + ")",
        1, "thermal define")
    # Userspace thermal.conf can set a low target; never go below ours.
    s = sub_exact(
        s, r"^\tcpu_target_tj = TARGET_TJ;$",
        "\tif (TARGET_TJ < SWIFTZ_THROTTLE_TEMP)\n"
        "\t\tTARGET_TJ = SWIFTZ_THROTTLE_TEMP;\n"
        "\tcpu_target_tj = TARGET_TJ;", 1, "thermal target floor")
    # Below the threshold the adaptive cooler releases its power limit.
    for func in (r"_adaptive_power_ppb\b", r"_adaptive_power\b"):
        m = re.search(r"^static int " + func + r"\s*\n?\(", s, flags=re.M)
        if not m:
            fail("thermal: function not found " + func)
        old = "if (cl_dev_adp_cpu_state_active == 1) {"
        i = s.find(old, m.end())
        if i < 0:
            fail("thermal: trigger condition not found in " + func)
        new = ("if (cl_dev_adp_cpu_state_active == 1\n"
               "\t    && curr_temp >= SWIFTZ_THROTTLE_TEMP) {")
        s = s[:i] + new + s[i + len(old):]
    ATM.write_text(s)
    print("thermal: no adaptive CPU/GPU throttling below %d mC" % THROTTLE_TEMP)

def patch_gpu():
    if not GPU_OPP.exists():
        fail("oc: gpu opp header missing")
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

def patch_oc():
    for path in (CPU_OPP, CPU_PV, HYBRID, EEM, ATM, PLATFORM_H,
                 CPUFREQ_MAIN, CPUFREQ_CORE, SCHEDPLUS, PLATFORM_C):
        if not path.exists():
            fail("oc: missing " + str(path))
    patch_cpu_tables()
    if CPU_DVFS_IN_KERNEL:
        patch_kernel_dvfs()
        if CPU_PLL_DIRECT:
            patch_cpu_pll()
    else:
        patch_hybrid()
    patch_eem()
    patch_thermal()
    patch_gpu()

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
