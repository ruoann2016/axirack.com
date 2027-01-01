# -*- coding: utf-8 -*-
"""
Nettrix catalog data module — v8 (Task A).

Source: ref/nettrix-crawl/ (nettrix.com.cn official product pages, crawled
2027-01). 19 models: 9 common-rack + 4 storage-server/rack + 4 en-site rack
models + 7 AI GPU servers + ... see PAGES below.

Spec text on en-language detail pages comes from the official English pages
(G30 models) or is a faithful English rendering of the official Chinese
specifications (G50/G55/G65/G45/G40 models). No invented parameters, no prices.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRAWL_DIR = os.path.join(ROOT, "ref", "nettrix-crawl")
IMG_DIR = os.path.join(CRAWL_DIR, "images")
ASSET_BASE = "assets/products_ntx"

ATTR_LABELS = {
    "Form factor": "Form factor",
}

OS_LIST = ("Microsoft Windows Server, Red Hat Enterprise Linux, SUSE Linux "
           "Enterprise Server, CentOS, Ubuntu, VMware ESXi and others")

EN_MANAGEMENT = ("Integrated BMC chip, external 1Gbps RJ45 management port; "
                 "Redfish, SNMP, IPMI 2.0; remote management via iKVM/HTML5")

# ---------------------------------------------------------------- spec blocks
# Each spec table is a list of [label, value] rows (single-column tables).
_S_R620G50 = [
    ["Form factor", "2U rack server"],
    ["Processor", "Up to 2× 4th/5th Gen Intel® Xeon® Scalable processors, TDP up to 385 W"],
    ["Memory", "32× DDR5 memory slots, up to 5600 MHz; memory mirroring, memory sparing and memory fault isolation; 16 additional slots expandable via CXL"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: 4G/8G cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup and RAID key secure boot"],
    ["Local storage", "Up to 20× 3.5\" or 43× 2.5\" drives, up to 36× NVMe; up to 36× E1.s or 36× E3.S; 2× SATA/PCIe M.2 and 1× onboard eMMC; up to 16× SATA drives via the onboard controller"],
    ["Network", "OCP 3.0 NIC with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 17× PCIe 5.0 expansion slots plus 2× OCP slots"],
    ["Power supply", "Optional 800 W/1300 W/2000 W/2700 W CRPS high-efficiency platinum/titanium hot-plug PSUs, 1+1 redundancy, 100–240 Vac"],
    ["Fan modules", "6 hot-plug fan modules, up to N+2 redundancy"],
    ["Management", EN_MANAGEMENT + "; dual-flash BMC backup"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 45 °C"],
    ["Chassis dimensions", "770 mm (L) × 446 mm (W) × 87 mm (H), without ears; 770 × 482 × 87 mm with ears"],
    ["Weight (max)", "40 kg depending on configuration"],
]

_S_R610G50 = [
    ["Form factor", "1U rack server"],
    ["Processor", "2× 4th/5th Gen Intel® Xeon® Scalable processors"],
    ["Memory", "32× DDR5 memory slots, up to 5600 MHz; memory mirroring, memory sparing and memory fault isolation; 16 additional slots expandable via CXL"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Up to 4× 3.5\" or 10× 2.5\" hot-swap drives, NVMe compatible; 2× SATA/PCIe M.2 and 1× onboard eMMC"],
    ["Network", "1× OCP 3.0 with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 2× PCIe 5.0 expansion slots plus 1× OCP 3.0 slot"],
    ["Power supply", "Optional 1300 W/2000 W/2200 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy, 100–240 Vac"],
    ["Fan modules", "8 hot-plug fan modules, N+1 redundancy"],
    ["Management", EN_MANAGEMENT + "; dual-flash BMC backup"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 45 °C"],
    ["Chassis dimensions", "796 mm (L) × 435 mm (W) × 43.5 mm (H)"],
    ["Weight (max)", "25 kg depending on configuration"],
]

_S_R420G50 = [
    ["Form factor", "2U rack server"],
    ["Processor", "Up to 2× 4th/5th Gen Intel® Xeon® Scalable processors, up to 270 W"],
    ["Memory", "Up to 16× DDR5 memory slots, up to 5600 MHz; memory mirroring, memory sparing and memory fault isolation"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID secure boot"],
    ["Local storage", "Up to 12× 3.5\" or 14× 2.5\" hot-swap drives, up to 12× NVMe; 2× M.2"],
    ["Network", "2× onboard Gigabit RJ45 and 1× OCP 3.0 with NCSI"],
    ["PCIe expansion", "Up to 7× PCIe slots including 1 dedicated OCP slot; 5× PCIe 5.0 slots"],
    ["Power supply", "Optional 800 W/1300 W/2000 W/2200 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "3× 8038/8056 fan modules"],
    ["Management", "Integrated BMC chip, 1Gbps RJ45 management port; Redfish, SNMP, IPMI 2.0; remote management and diagnostics"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 45 °C"],
    ["Chassis dimensions", "680 mm (L) × 466 mm (W) × 87 mm (H), without ears"],
    ["Weight (max)", "40 kg depending on configuration"],
]

_S_R320G65 = [
    ["Form factor", "2U single-socket rack server"],
    ["Processor", "1× Intel® Xeon® 6 processor, TDP up to 550 W"],
    ["Memory", "12× DDR5 memory slots (RDIMM/MRDIMM), up to 8800 MHz; 16 additional slots expandable via CXL"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Up to 20× 3.5\" or 45× 2.5\" drives, up to 23× NVMe; up to 22× E1.s/E3.s SSDs; 1× PCIe M.2 and 1× onboard eMMC"],
    ["Network", "2× OCP 3.0; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe / GPU expansion", "Up to 10× PCIe 5.0 slots; up to 4× FHFL dual-width GPUs, or 6× FHFL single-width GPUs, or 8× HHHL single-width GPUs"],
    ["Power supply", "Optional 800 W/1300 W/2000 W/2700 W/3200 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "6 hot-plug fan modules, N+2 redundancy"],
    ["Management", EN_MANAGEMENT + "; dual-flash BMC backup"],
    ["Operating system", "Microsoft Windows Server, Red Hat Enterprise Linux, SUSE Linux Enterprise Server, CentOS, Ubuntu, VMware ESXi, Kylin, Redflag and others"],
    ["Working temperature", "5 °C – 45 °C"],
    ["Chassis dimensions", "850 mm (L) × 446 mm (W) × 87 mm (H), without ears"],
    ["Weight (max)", "40 kg depending on configuration"],
]

_S_R620G40 = [
    ["Form factor", "2U rack server"],
    ["Processor", "Up to 2× 3rd Gen Intel® Xeon® Scalable processors"],
    ["Chipset", "Intel C62x series chipset"],
    ["Memory", "Up to 32× DDR4 slots (RDIMM/LRDIMM), up to 3200 MHz; ECC, mirroring, sparing; up to 16× DCPMM"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Up to 16× 3.5\" or 32× 2.5\" drives, NVMe compatible; 2× SATA/PCIe M.2 and 1× onboard eMMC"],
    ["Network", "1× OCP 3.0 with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 10× PCIe 4.0 slots, incl. 1 drive-controller slot and 1 OCP slot (configuration dependent)"],
    ["Power supply", "Optional 800 W/1300 W/1600 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "4 hot-plug fan modules, N+1 redundancy"],
    ["Management", "Integrated BMC chip, 1Gbps RJ45 management port; Redfish, SNMP, IPMI 2.0; graphical remote monitoring incl. remote power control, firmware updates and virtual media"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 45 °C"],
]

_S_R610G40 = [
    ["Form factor", "1U rack server"],
    ["Processor", "2× 3rd Gen Intel® Xeon® Scalable processors"],
    ["Chipset", "Intel C621A series chipset"],
    ["Memory", "32× DDR4 slots, up to 3200 MHz; ECC, mirroring, sparing; up to 16× DCPMM"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup"],
    ["Local storage", "Front: up to 4× 3.5\" or 10× 2.5\" drives, up to 8× NVMe; rear: up to 2× 2.5\"; 2× SATA M.2 and 1× onboard eMMC"],
    ["Network", "1× OCP 3.0 with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 5× PCIe slots, incl. 1 drive-controller slot and 1 OCP slot; 3× PCIe 4.0 slots"],
    ["Power supply", "Optional 800 W/1200 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "8 hot-plug fan modules, N+1 redundancy"],
    ["Management", EN_MANAGEMENT],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 45 °C"],
]

_S_R640G50 = [
    ["Form factor", "4U rack server"],
    ["Processor", "2× 4th/5th Gen Intel® Xeon® Scalable processors, TDP up to 385 W"],
    ["Memory", "32× DDR5 memory slots, up to 5600 MHz; memory mirroring, memory sparing and memory fault isolation; 16 additional slots expandable via CXL"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Front: up to 24× 3.5\" drives, NVMe compatible, hot-swap; rear: up to 16× 3.5\" and 4× 2.5\"; 2× SATA/PCIe M.2 and 1× onboard eMMC"],
    ["Network", "OCP 3.0 NIC with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 10× PCIe 5.0 slots, incl. 1 OCP slot"],
    ["Power supply", "Optional 800 W/1300 W/2000 W/2200 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "4 hot-plug fan modules"],
    ["Management", EN_MANAGEMENT + "; dual-flash BMC backup"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 45 °C"],
    ["Chassis dimensions", "175.5 mm (H) × 446 mm (W) × 798 mm (D)"],
    ["Weight (max)", "58 kg depending on configuration"],
]

_S_R640G40 = [
    ["Form factor", "Rack/tower convertible high-density storage server"],
    ["Processor", "2× 3rd Gen Intel® Xeon® Scalable processors, up to 270 W"],
    ["Memory", "32× DDR4 slots, up to 3200 MHz; ECC, mirroring, sparing"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup"],
    ["Local storage", "Front: up to 24× 3.5\" drives; rear: up to 12× 3.5\" and 4× 2.5\", up to 8× NVMe; 2× SATA M.2 and 1× onboard eMMC"],
    ["Network", "1× OCP 3.0 with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 10× PCIe slots, incl. 1 drive-controller slot and 1 OCP slot; 4× single-width GPUs supported"],
    ["Power supply", "Optional 800 W/1200 W/1300 W CRPS high-efficiency platinum hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "4 hot-plug fan modules"],
    ["Management", EN_MANAGEMENT],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 40 °C"],
    ["Chassis dimensions", "175.5 mm (H) × 446 mm (W) × 797 mm (D)"],
    ["Weight (max)", "58 kg depending on configuration"],
]

_S_X680G55 = [
    ["Form factor", "8U rack server"],
    ["Processor", "2× 4th/5th Gen Intel® Xeon® Scalable processors, TDP up to 350 W"],
    ["Memory", "32× DDR5 memory slots, up to 5600 MHz (1DPC); ECC, mirroring, sparing"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Front: 12× 3.5\" (incl. 4× NVMe) + 8× 2.5\" NVMe, hot-swap; up to 2× M.2"],
    ["Network", "1× OCP 3.0 with NCSI; multiple optional interfaces"],
    ["PCIe expansion", "Up to 9× PCIe 5.0 slots, 1× OCP slot, 1 dedicated RAID slot; smart NIC support"],
    ["GPU support", "8× NVLink-connected GPUs"],
    ["Power supply", "6× 3000 W/3300 W 54 V high-efficiency hot-plug PSUs (2× 2700 W also supported); 54 V 3+3 and 12 V 1+1 redundancy"],
    ["Fan modules", "14 hot-plug fan modules, N+1 redundancy"],
    ["Operating system", "Red Hat Enterprise Linux, SUSE Linux Enterprise Server, CentOS, Ubuntu, VMware ESXi and others"],
    ["Working temperature", "5 °C – 35 °C"],
]

_S_X640G50 = [
    ["Form factor", "4U rack server"],
    ["Processor", "2× 4th/5th Gen Intel® Xeon® Scalable processors, TDP up to 350 W"],
    ["Memory", "32× DDR5 memory slots, up to 5600 MHz (1DPC); ECC, mirroring, sparing"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Front: up to 24× 3.5\"/2.5\" drives, up to 16× NVMe, hot-swap; 2× M.2 and 1× onboard eMMC"],
    ["Network", "1× OCP 3.0 with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "1 dedicated RAID slot; 12× PCIe 5.0 slots (excluding RAID/OCP); up to 10× dual-width GPUs"],
    ["Power supply", "2700 W CRPS high-efficiency platinum hot-plug PSUs, 2+2 redundancy"],
    ["Fan modules", "8 hot-plug fan modules, up to N+1 redundancy"],
    ["Management", EN_MANAGEMENT + "; dual-flash BMC backup"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 35 °C"],
]

_S_X620G50 = [
    ["Form factor", "2U rack server"],
    ["Processor", "2× 4th/5th Gen Intel® Xeon® Scalable processors, TDP up to 385 W"],
    ["Memory", "32× DDR5 memory slots, up to 5600 MHz; memory mirroring, memory sparing and memory fault isolation"],
    ["Storage controller", "Pass-through and RAID 0/1/10/5/50/6/60; with a RAID controller: 4G/8G cache with super-capacitor protection, RAID level migration, disk roaming, self-diagnostics, web remote setup, RAID key secure boot"],
    ["Local storage", "Front: up to 12× 3.5\" hot-swap or 24× 2.5\" drives (24× NVMe compatible), hot-swap; 2× SATA/PCIe M.2 and 1× onboard eMMC"],
    ["Network", "OCP 3.0 NIC with NCSI; optional 2×1GE, 2×10GE, 2×25GE, 2×100GE, 2×200GE and other interfaces"],
    ["PCIe expansion", "Up to 9× PCIe 5.0 slots, incl. 1 OCP slot; up to 4× dual-width or 6× single-width GPUs"],
    ["Power supply", "Optional 2000 W/2700 W/3200 W CRPS high-efficiency platinum/titanium hot-plug PSUs, 1+1 redundancy"],
    ["Fan modules", "6× 6056 hot-plug fan modules, N+2 redundancy"],
    ["Management", EN_MANAGEMENT + "; dual-flash BMC backup"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 35 °C"],
    ["Chassis dimensions", "770 mm (L) × 446 mm (W) × 87 mm (H), without ears"],
    ["Weight (max)", "45 kg depending on configuration"],
]

_S_X660G45 = [
    ["Form factor", "6U rack server chassis"],
    ["Processor", "2× 3rd Gen Intel® Xeon® Scalable processors"],
    ["Chipset", "Intel C621A series chipset"],
    ["Memory", "32× DDR4 memory slots, 3200 MHz, ECC"],
    ["Local storage", "CPU bay: up to 12× 3.5\"/2.5\" drives; GPU bay: 8× 2.5\" U.2 drives directly connected to GPUs (0/4/8 drives optional); 2× M.2"],
    ["Network", "Optional dual-port 10G RJ45, dual-port 25G optical, dual-port 10G optical and other interfaces"],
    ["PCIe expansion", "Up to 10× PCIe 4.0 slots (incl. 1 OCP)"],
    ["GPU support", "8× NVIDIA SXM4 GPUs, NVIDIA NVLink interconnect"],
    ["Other ports", "1× dedicated IPMI management port, 1× serial, 2× front USB 3.0, 2× rear USB 3.0, front and rear VGA"],
    ["Power supply", "Optional 54 V 3000 W or 3500 W CRPS high-efficiency platinum PSUs, 3+1 or 2+2 redundancy"],
    ["Management", "Dual integrated BMC chips; IPMI 2.0, SOL, KVM over IP, virtual media; 1Gbps RJ45 management port with NCSI"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 35 °C"],
    ["Chassis dimensions", "263.5 mm (H) × 481 mm (W) × 798 mm (D)"],
    ["Weight (full config)", "105 kg"],
]

_S_X640G40 = [
    ["Form factor", "4U rack server chassis"],
    ["Processor", "2× 3rd Gen Intel® Xeon® Scalable processors"],
    ["Chipset", "Intel C621A series chipset"],
    ["Memory", "32× DDR4 memory slots, 3200 MHz, ECC, RDIMM/LRDIMM"],
    ["Local storage", "24× 3.5\" drives; 16× U.2 SSDs; 2× M.2 SATA SSDs"],
    ["Network", "Optional dual-port Gigabit RJ45, dual-port 25G optical, dual-port 10G optical, InfiniBand and other interfaces"],
    ["PCIe expansion", "12× PCIe 4.0 slots (incl. 1 OCP NIC; ≥4 full-height full-length slots, 8× PCIe x16)"],
    ["GPU support", "Including but not limited to: NVIDIA A800, A40, A10, Tesla T4, RTX 8000/6000/5000/4000 — other GPUs on request"],
    ["Other ports", "1× dedicated IPMI management port, 1× serial, 2× front USB 3.0, 2× rear USB 3.0, front and rear VGA"],
    ["Power supply", "Optional 1200 W/1600 W/2000 W CRPS high-efficiency platinum PSUs, 3+1 or 2+2 redundancy"],
    ["Management", "Dual integrated BMC chips; IPMI 2.0, SOL, KVM over IP, virtual media; 1Gbps RJ45 management port with NCSI"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 35 °C"],
    ["Chassis dimensions", "175.8 mm (H) × 432 mm (W) × 798 mm (D)"],
    ["Weight (full config)", "84 kg"],
]

_S_X620G40 = [
    ["Form factor", "2U rack server chassis"],
    ["Processor", "2× 3rd Gen Intel® Xeon® Scalable processors"],
    ["Chipset", "Intel C621A series chipset"],
    ["Memory", "32× DDR4 memory slots, 3200 MHz, ECC, RDIMM/LRDIMM"],
    ["Storage controller", "Onboard 1× PCIe 4.0 x8 slot for SAS/RAID controller; RAID 0/1/5/6"],
    ["Local storage", "Front: up to 12× 3.5\" drives, up to 8× NVMe, hot-swap; rear: up to 4× 2.5\" drives, up to 4× NVMe; 2× M.2 SATA SSDs"],
    ["Network", "Optional dual-port 10G RJ45, dual-port 25G optical, dual-port 10G optical and other interfaces"],
    ["PCIe expansion", "Up to 10× PCIe 4.0 x16 slots (incl. 1 OCP NIC), full-height full-length support"],
    ["GPU support", "Dual-width GPUs; including but not limited to: NVIDIA A800/L20, A40, A10, Tesla T4/L2 — other GPUs on request"],
    ["Other ports", "1× dedicated IPMI management port, 2× front USB 2.0, 2× rear USB 3.0, rear VGA"],
    ["Power supply", "Optional 2000 W or 2200 W CRPS high-efficiency platinum PSUs, 1+1 redundancy"],
    ["Management", "Integrated BMC chip, OS-independent remote operation; 1Gbps RJ45 management port; Redfish, SNMP, IPMI 2.0; graphical remote monitoring"],
    ["Operating system", OS_LIST],
    ["Working temperature", "5 °C – 35 °C"],
]

# en-site G30 models: official English specs, reformatted as rows
def _en_rows(parsed):
    rows = []
    for k, v in parsed["specs"]:
        k = (k.replace("PCI-Eexpandability", "PCIe expansion")
              .replace("PCI-E expandability", "PCIe expansion")
              .replace("Working temperature", "Working temperature")
              .replace("processor", "Processor")
              .replace("Cabinet size", "Chassis dimensions")
              .replace("Weight under full configuration", "Weight (max)")
              .replace("Graphic card", "Graphics")
              .replace("Operating system", "Operating system")
              .replace("Product certification", "Certification")
              .replace("Network interface", "Network")
              .replace("Local storage", "Local storage")
              .replace("Storage controller", "Storage controller")
              .replace("Fan module", "Fan modules")
              .replace("Power supply", "Power supply")
              .replace("Other interfaces", "Other interfaces")
              .replace("Management", "Management")
              .replace("Memory", "Memory")
              .replace("Chipset", "Chipset")
              .replace("Model", "Form factor"))
        rows.append([k.strip(), v.strip()])
    return rows

# ---------------------------------------------------------------- stock
RACK = "servers"
GPU = "gpu"


def _p(slug, model, title, cat, spec, intro, images=None, prose_extra=None):
    return {
        "slug": slug,
        "title": title,
        "model": model,
        "brand": "Nettrix",
        "cat": cat,
        "attrs": {"Brand Name": "Nettrix", "Model Number": model},
        "sku_label": "Nettrix " + model,
        "tables": [spec] if spec else [],
        "prose": intro,
        "local_images": images or [],
    }


def _li(*items):
    return [("p", )]  # placeholder, not used


_STOCK = [
    # ---- common rack (official zh pages, EN rendering of official specs)
    _p("nettrix-r620-g50-2u-rack-server", "R620 G50",
       "Nettrix R620 G50 2U Dual-Socket Rack Server", RACK, _S_R620G50,
       [("p", "Nettrix R620 G50 is a high-end 2U dual-socket rack server based on "
              "4th/5th Gen Intel® Xeon® Scalable processors (TDP up to 385 W). "
              "Resources can be flexibly configured for cloud computing, high-performance "
              "computing, cloud storage, big data, virtualization and office systems."),
        ("h", "Highlights"),
        ("li", "Up to 64 cores per CPU; up to 32× DDR5 memory at up to 5600 MHz (+75% memory bandwidth)"),
        ("li", "20× 3.5\" or 43× 2.5\" drives, NVMe SSD compatible"),
        ("li", "OCP 3.0 NIC and PCIe plug-in cards, full PCIe 5.0 support"),
        ("li", "Tool-free maintenance, out-of-band visual management, crash logging, component health monitoring")],
       ["p1576_941d3787d248f31223b621adae1e254a.png",
        "p1576_7b91500cb963dc9847b4193c35c18b82.png",
        "p1576_deabec49307f112c1e994dec90c76ca7.png",
        "p1576_33fde1a38306c07782dce6c991ccd03c.png"]),
    _p("nettrix-r610-g50-1u-rack-server", "R610 G50",
       "Nettrix R610 G50 1U High-Density Rack Server", RACK, _S_R610G50,
       [("p", "Nettrix R610 G50 is a 1U dual-socket high-density rack server with "
              "4th/5th Gen Intel® Xeon® Scalable processors. It doubles computing "
              "power per rack unit: up to 64 cores per CPU and 32× DDR5 memory at "
              "up to 5600 MHz, with OCP 3.0 and PCIe 5.0 expansion.")],
       ["p1577_3c0a74b5752fa924305767bf93145057.png",
        "p1577_c3a61ffdbe8c4a3ba6e73ed0f067af31.png",
        "p1577_b55d4f89d6695b8ea0f7732bbaedc0f816.png",
        "p1577_e440bae62fb3a1baa5a1e73fd74f67f74aaf.png"]),
    _p("nettrix-r420-g50-2u-rack-server", "R420 G50",
       "Nettrix R420 G50 2U Rack Server", RACK, _S_R420G50,
       [("p", "Nettrix R420 G50 is a 2U rack server with 4th/5th Gen Intel® Xeon® "
              "Scalable processors, built-in accelerators and flexible memory/network "
              "configuration — a cost-effective platform for a broad range of workloads."),
        ("h", "Highlights"),
        ("li", "Up to 2× 4th/5th Gen Intel Xeon Scalable processors (up to 270 W)"),
        ("li", "16× DDR5 memory up to 5600 MHz (+62% memory bandwidth)"),
        ("li", "12× 3.5\" or 14× 2.5\" drives, 12× NVMe compatible"),
        ("li", "2× onboard Gigabit RJ45, 1× OCP 3.0, up to 7× PCIe slots")],
       ["p1594_66996430b95b6b3cbdf1474d63aaecfe.png",
        "p1594_58e7bbef4a9b0b0bb0b3b1d5a2afd70212e4a1e92178a8f62f0e8c094ccb0.png",
        "p1594_ad1ad4bd6e9f419ba2afd70212e4a1e92178a8f62f0e8c094ccb0.png",
        "p1594_26cdc7179e21c9e21a1e92178a8f62f0e8c094ccb0.png"]),
    _p("nettrix-r320-g65-2u-single-socket-server", "R320 G65",
       "Nettrix R320 G65 2U Single-Socket Rack Server (Intel Xeon 6)", RACK, _S_R320G65,
       [("p", "Nettrix R320 G65 is a high-end 2U single-socket rack server based on "
              "Intel® Xeon® 6 processors (TDP up to 550 W, up to 128 cores per CPU). "
              "Up to 12× DDR5 memory at up to 8800 MHz, support for 4 double-width GPUs, "
              "E3.S and CXL technologies. The single-socket design reduces CPU-memory "
              "access latency and shrinks the blast radius for higher fault tolerance."),
        ("h", "Highlights"),
        ("li", "Intel Xeon 6 processor, up to 128 cores, 550 W air-cooling support"),
        ("li", "12× DDR5 RDIMM/MRDIMM up to 8800 MHz, CXL expansion for 16 more slots"),
        ("li", "Up to 45× 2.5\" drives, 23× NVMe, 22× E1.s/E3.s SSDs"),
        ("li", "Up to 4× FHFL dual-width GPUs; AI-powered management tool with 70+ control operations")],
       ["p1616_0b065b608cc5ee8f4c3203bb0bf7afc6.png",
        "p1616_a1e80ab7e1b65ccb0e37f6b68bb7ecae.png",
        "p1616_421fd0e6f146dcc8cff3b10cc78e3fbf.png",
        "p1616_dc422d55ba3455c42d992c47e2ddb4f7.png"]),
    _p("nettrix-r620-g40-2u-rack-server", "R620 G40",
       "Nettrix R620 G40 2U Rack Server", RACK, _S_R620G40,
       [("p", "Nettrix R620 G40 is a 2U dual-socket rack server supporting 3rd Gen "
              "Intel® Xeon® Scalable processors: 3-UPI interconnect at up to 11.2 GT/s, "
              "DDR4 3200 MHz memory (+45% bandwidth vs the previous generation) and "
              "full PCIe 4.0 support. Flexible configuration of compute, network and "
              "storage with 16× 3.5\" or 32× 2.5\" drives, NVMe compatible.")],
       ["p1551_e74f7e39ad04c576fa91cae81ed5ba97.png",
        "p1551_aae06dde8dc04b0bb0b3b1d5fc9c1f921411ca9ae0805a425fc9c1f921411.png",
        "p1551_fc9c1f921411c9ae0805a425fc9c1f921411aae06dde8dc04b0bb0b3b1d5.png",
        "p1551_ca9ae0805a425fc9c1f921411aae06dde8dc04b0bb0b3b1d5fc9c1f92141.png"]),
    _p("nettrix-r610-g40-1u-rack-server", "R610 G40",
       "Nettrix R610 G40 1U Rack Server", RACK, _S_R610G40,
       [("p", "Nettrix R610 G40 is a 1U dual-socket rack server with 3rd Gen Intel® "
              "Xeon® Scalable processors: 3-UPI interconnect, DDR4 3200 MHz memory and "
              "PCIe 4.0. The 1U chassis offers 4× 3.5\" or 12× 2.5\" drives (NVMe "
              "compatible) with OCP 3.0 network expansion.")],
       ["p1552_c222e4d7b23bbd68d956180d668e3583.png",
        "p1552_520e359f9d37520e359f9d37c4ba5e1959a5e9d4.png",
        "p1552_adca8328c4baadca8328c4ba520e359f9d37520e359f9d37.png",
        "p1552_ac92b76c9ae1ac92b76c9ae14e61a8224c50b7391ab6e70d520e359f9d37.png"]),
    _p("nettrix-r640-g50-4u-storage-server", "R640 G50",
       "Nettrix R640 G50 4U High-Density Storage Server", RACK, _S_R640G50,
       [("p", "Nettrix R640 G50 is a 4U high-density storage server with 4th/5th Gen "
              "Intel® Xeon® Scalable processors, 32× DDR5 memory and PCIe 5.0. Up to "
              "40× 3.5\" and 4× 2.5\" drives provide massive local storage capacity "
              "with large-capacity SATA media support.")],
       ["p1580_6a3d1e118a1ebf5c40f21f48db8e9de6.png",
        "p1580_5c55cc0e9d2d160f4d4490675c55cc0e9d2d16ddc0432d2355c91c501de2.png",
        "p1580_1978dd47ff8f15186c853c39b5060586a2d416ddc0432d2355c91c501de2.png",
        "p1580_25f4e9a883591977dd47ff8f15186c853c39b5060586a2d416ddc0432d23.png"]),
    _p("nettrix-r640-g40-rack-tower-storage-server", "R640 G40",
       "Nettrix R640 G40 Rack/Tower High-Density Storage Server", RACK, _S_R640G40,
       [("p", "Nettrix R640 G40 is a rack/tower convertible high-density storage server "
              "with 3rd Gen Intel® Xeon® Scalable processors. 36× 3.5\" and 4× 2.5\" "
              "drives in 4U, NVMe compatible, with flexible storage-controller "
              "configuration to balance cost and performance.")],
       ["p1583_3c768ae54ad4b816b8539a84cb3d46f1.png",
        "p1583_bb229fcd1c88bb229fcd1c88fcb7bcea88c115f2fbb234196eb67ddc8b86.png",
        "p1583_18ee0b9efa14bbebf7425431b2fa259136c0f3d0fe3fff11a6975732e5c7.png",
        "p1583_fcb7bcea88c1bb229fcd1c88fcb7bcea88c115f2fbb234196eb67ddc8b86.png"]),
    # ---- en-site rack models (official English specs)
    _p("nettrix-r620-g30-2u-rack-server", "R620 G30",
       "Nettrix R620 G30 2U Dual-Socket Rack Server", RACK, [],
       [("p", "Nettrix R620 G30 makes full use of computing, memory and network resources "
              "within a limited space and allows flexible configuration based on business "
              "needs, with excellent cost-effectiveness and energy efficiency. Suitable "
              "for Internet, finance, communications and transportation workloads."),
        ("h", "Platform highlights"),
        ("li", "2× 2nd Gen Intel® Xeon® Scalable processors, new 3-UPI interconnect at up to 10.4 GT/s"),
        ("li", "DDR4 memory at up to 2933 MHz (+20% memory bandwidth vs the previous generation)"),
        ("li", "Twelve 3.5-inch or twenty-eight 2.5-inch drives, NVMe SSD compatible"),
        ("li", "Integrated Gigabit NIC, expandable with OCP NIC and PCIe plug-in NICs"),
        ("li", "Open management platform: Redfish, IPMI, SNMP; intelligent fan speed control")]),
    _p("nettrix-r610-g30-1u-rack-server", "R610 G30",
       "Nettrix R610 G30 1U High-Density Rack Server", RACK, [],
       [("p", "Nettrix R610 G30 is a high-density 1U rack server with Intel® Xeon® "
              "Scalable processors, integrating performance, density and expandability "
              "for intensive data-center deployments. Ideal for Internet, communications "
              "and cloud computing environments that demand deployment density."),
        ("h", "Platform highlights"),
        ("li", "2× 2nd Gen Intel® Xeon® Scalable processors, Intel C620 chipset"),
        ("li", "24× DDR4 memory slots at up to 2933 MHz, ECC/mirroring/sparing"),
        ("li", "4× 3.5\" or 8× 2.5\" front drives, 4× NVMe compatible"),
        ("li", "5× PCIe 3.0 slots, onboard 2× GE + 1× OCP with NCSI")]),
    _p("nettrix-r420-g30-2u-rack-server", "R420 G30",
       "Nettrix R420 G30 2U Rack Server", RACK, [],
       [("p", "Nettrix R420 G30 is a cost-effective dual-socket 2U rack server combining "
              "computing capability with ultimate cost optimization and flexible "
              "memory/network configuration — for big data, virtualization, databases "
              "and other business scenarios with high ROI."),
        ("h", "Platform highlights"),
        ("li", "2× 2nd Gen Intel® Xeon® Scalable processors, Intel C620 chipset"),
        ("li", "16× DDR4 memory slots at up to 2933 MHz"),
        ("li", "12× front drives (3.5\"/2.5\"), 8× NVMe compatible"),
        ("li", "6× PCIe 3.0 slots, onboard 2× GE + 1× OCP with NCSI")]),
    _p("nettrix-r840-g30-4u-mission-critical-server", "R840 G30",
       "Nettrix R840 G30 4U Mission-Critical Rack Server", RACK, [],
       [("p", "Nettrix R840 G30 is a high-end 4U server tailored for mission-critical "
              "workloads such as databases, virtualization, big data, cloud computing "
              "and U2L, delivering outstanding reliability through strong computing "
              "and expansion capabilities."),
        ("h", "Platform highlights"),
        ("li", "4× 2nd Gen Intel® Xeon® Scalable processors, Intel C620 chipset"),
        ("li", "48× DDR4 memory slots at up to 2933 MHz, ECC/mirroring/sparing"),
        ("li", "24× 2.5\" drives, 8× NVMe compatible"),
        ("li", "14× PCIe 3.0 slots; integrated dual-port 1G RJ45 and dual-port 10G optical")]),
    # ---- AI GPU servers
    _p("nettrix-x680-g55-8u-gpu-server", "X680 G55",
       "Nettrix X680 G55 8U AI GPU Server (8× NVLink GPU)", GPU, _S_X680G55,
       [("p", "Nettrix X680 G55 is a high-end 8U AI server based on 4th/5th Gen Intel® "
              "Xeon® Scalable processors. Eight NVLink-connected GPUs enable high-"
              "performance online training and inference, with GPU Direct optimization "
              "for deep-learning training efficiency. Full PCIe 5.0 support and 32× "
              "DDR5 memory at up to 5600 MHz.")],
       ["p1590_6d6a2f4e64c5d25a5b6caf4599e12f96439e459b21bc6df6e0a4752479f6.png",
        "p1590_a9550774c3dd99e12f96439e459b21bc6df6e0a4752479f6d25a5b6caf45.png",
        "p1590_459b21bc6df6d25a5b6caf4599e12f96439ee0a4752479f66d6a2f4e64c5.png",
        "p1590_e0a4752479f6d25a5b6caf45459b21bc6df699e12f96439ea9550774c3dd.png"]),
    _p("nettrix-x640-g50-4u-gpu-server", "X640 G50",
       "Nettrix X640 G50 4U AI GPU Server (10× Dual-Width GPU)", GPU, _S_X640G50,
       [("p", "Nettrix X640 G50 is a high-end 4U AI server with 4th/5th Gen Intel® "
              "Xeon® Scalable processors, 32× DDR5 memory at up to 5600 MHz and up to "
              "10 dual-width GPUs — designed for high-performance online inference with "
              "eight professional GPUs interconnected.")],
       ["p1591_9d1f6da3c35958d0f39db8795156401a72f3b0f4ff95250e5e1959a5e9d4.png",
        "p1591_58d0f39db87958d0f39db8795156401a72f3b0f4ff95250e5e1959a5e9d4.png",
        "p1591_5156401a72f358d0f39db8795156401a72f3b0f4ff95250e5e1959a5e9d4.png",
        "p1591_b0f4ff95250e58d0f39db8795156401a72f3b0f4ff95250e5e1959a5e9d4.png"]),
    _p("nettrix-x620-g50-2u-gpu-server", "X620 G50",
       "Nettrix X620 G50 2U AI GPU Server", GPU, _S_X620G50,
       [("p", "Nettrix X620 G50 is a high-end 2U AI server with 4th/5th Gen Intel® "
              "Xeon® Scalable processors (TDP up to 385 W), 32× DDR5 memory at up to "
              "5600 MHz, full PCIe 5.0 support and up to 4 dual-width or 6 single-width "
              "GPUs — for cloud computing, AI training and inference workloads.")],
       ["p1575_f791e7aff7e63c7bf1bf6f4f24a9513f7bd7cced721e0549acc09a2ef5c3.png",
        "p1575_3c7bf1bf6f4f24a9513f7bd7cced721e0549acc09a2ef5c3af2e1744f065.png",
        "p1575_21438207ee46cced721e0549acc09a2ef5c3af2e1744f065f98f28c20129.png",
        "p1575_af2e1744f065f98f28c20129cced721e0549acc09a2ef5c3f791e7aff7e6.png"]),
    _p("nettrix-x660-g45-6u-sxm4-gpu-server", "X660 G45",
       "Nettrix X660 G45 6U GPU Server (8× NVIDIA SXM4)", GPU, _S_X660G45,
       [("p", "Nettrix X660 G45 is a high-performance computing platform purpose-built "
              "for deep-learning training: 8× NVIDIA SXM4 GPUs interconnected via "
              "NVIDIA NVLink, each GPU paired with dedicated 200G networking and "
              "directly attached U.2 storage. All major components, BIOS and BMC "
              "software are Nettrix self-designed and can be customized for volume "
              "deployments.")],
       ["p1556_d9c5782b0c44b3629d21f88d01b7dbae2fb7b69365d7f335165e85f24b2a.png",
        "p1556_b3629d21f88db3629d21f88d01b7dbae2fb7b69365d7f335165e85f24b2a.png",
        "p1556_01b7dbae2fb7b3629d21f88d01b7dbae2fb7b69365d7f335165e85f24b2a.png",
        "p1556_0417284fae49b69365d7f335165e85f24b2a01b7dbae2fb7b3629d21f88d.png"]),
    _p("nettrix-x640-g40-4u-gpu-server", "X640 G40",
       "Nettrix X640 G40 4U GPU Server (Training & Inference)", GPU, _S_X640G40,
       [("p", "Nettrix X640 G40 is an all-round GPU server for both training and "
              "inference: for training, 8× NVIDIA A800/A40 running full speed 24/7; "
              "for inference, 8× NVIDIA A10/T4 with high-density stream processing "
              "(100+ HD streams with 8× Tesla T4). 16× U.2 drives and rich network/"
              "storage I/O expansion for high-end computing platforms.")],
       ["p1555_faefc4b90a66b48eb375223ca6d3dd046d0cdafc8952eaf6bb882d31211a.png",
        "p1555_b48eb375223cb48eb375223ca6d3dd046d0cdafc8952eaf6bb882d31211a.png",
        "p1555_a6d3dd046d0cb48eb375223c98eb74062c18bb882d31211a3eb303476f9f.png",
        "p1555_dafc8952eaf6bb882d31211aa6d3dd046d0cfaefc4b90a66b48eb375223c.png"]),
    _p("nettrix-x620-g40-2u-gpu-server", "X620 G40",
       "Nettrix X620 G40 2U GPU Server", GPU, _S_X620G40,
       [("p", "Nettrix X620 G40 is a 2U GPU server with 3rd Gen Intel® Xeon® Scalable "
              "processors and upgraded PCIe 4.0 bus. 12× 3.5\"/2.5\" drive bays provide "
              "100+ TB of local storage; large-capacity storage combined with NVIDIA "
              "GPU acceleration covers online AI inference, GPU-assisted CAE and "
              "scientific computing, cloud desktops and rendering, cloud gaming and "
              "video transcoding."),
        ("h", "Typical configurations"),
        ("li", "Large storage + NVIDIA Tesla T4 — online AI inference"),
        ("li", "NVMe + NVIDIA A800 — GPU-assisted CAE and scientific computing"),
        ("li", "High-frequency CPU + NVIDIA A40 — dozens of concurrent cloud desktops and rendering")],
       ["p1553_3f40fd1af7cd3f40fd1af7cde4347e17a20ae8540dc7010aab0e93f5780b.png",
        "p1553_e4347e17a20a3f40fd1af7cde4347e17a20ae8540dc7010aab0e93f5780b.png",
        "p1553_e8540dc7010aab0e93f5780b3f40fd1af7cde4347e17a20ae8540dc7010a.png",
        "p1553_083f4ee20eb3ab0e93f5780be8540dc7010ae4347e17a20a3f40fd1af7cd.png"]),
    # ---- X640 G30 (official English page)
    _p("nettrix-x640-g30-4u-gpu-server", "X640 G30",
       "Nettrix X640 G30 4U GPU Server (Training & Inference)", GPU, [],
       [("p", "Nettrix X640 G30 is a versatile GPU server integrating training and "
              "inference functions. With dual-socket Intel® Xeon® Scalable processors "
              "it supports training with eight GPUs or inference with sixteen GPUs, "
              "and optimizes GPU interconnection topologies for different applications "
              "and models."),
        ("h", "Platform highlights"),
        ("li", "2× 2nd Gen Intel® Xeon® Scalable processors, Intel C620 chipset"),
        ("li", "16× DDR4 memory slots, up to 2933 MHz, expansion to 2 TB"),
        ("li", "24× 2.5\" front drives, 4× U.2 SSDs, 2× M.2 SATA SSDs"),
        ("li", "Config 1: 8× FHFL dual-width GPUs or 16× HHHL single-width; Config 2: 4× FHFL dual-width or 8× HHHL"),
        ("li", "GPUs incl. NVIDIA Tesla V100/V100S, Tesla T4, Quadro RTX 6000/8000 passive and more"),
        ("li", "1600 W/2000 W CRPS platinum PSUs, 3+1/2+2 redundancy; integrated BMC with IPMI 2.0")]),
]

# fix intentionally concatenated image filenames: build from crawl dir listing
def _resolve_images():
    """Match each product's intended unique images to files that exist in IMG_DIR."""
    import re as _re
    avail = os.listdir(IMG_DIR)
    by_prefix = {}
    for fn in avail:
        m = _re.match(r"(p\d+)_", fn)
        if m:
            by_prefix.setdefault(m.group(1), []).append(fn)
    # map product -> page id (from crawl filenames)
    parsed = json.load(open(os.path.join(CRAWL_DIR, "nettrix_parsed.json"),
                            encoding="utf-8"))
    id_by_model = {d["model"]: d["id"] for d in parsed}
    shared = {"0f7cf075a4feb9419ed161eaa7353e70.jpg",
              "d441d691325fc07716d24cc568722681.png",
              "2bd4847907774fbc802b8f7d3562ebb8.png",
              "b94cd2fa258f98bb956353a72b21ba99.png",
              "6693d02817618d444c58d4321393fe80.png",
              "a107e7d4586353c71e14e763615f44f2.png",
              "8d85d48533d1a27dd1b3bff2afebaa3d.png",
              "d2c2016b048f55ab6031bf778101aea1.png",
              "bd104dfbddcc23678c1794134fdce898.png",
              "a47b71ec6f2e3d9caada2210bbb42d5e.png",
              "e4a86fc4658b8445388578393c9bd982.png",
              "50445e785686c52b36c14997afdb40ef.png",
              "350c135d72116511efc44c59082160df.png"}
    # per page: first 4 non-shared images (crawled order = page order)
    picked = {}
    for d in parsed:
        pid = "p" + d["id"]
        cands = [f for f in by_prefix.get(pid, [])
                 if not any(s in f for s in shared)]
        # keep page order: re-sort by the order they appear in parsed images list
        order = []
        for src in d["images"]:
            base = src.split("?")[0]
            for f in cands:
                if f.endswith(base) or base in f:
                    if f not in order:
                        order.append(f)
        for f in cands:
            if f not in order:
                order.append(f)
        picked[d["model"]] = order[:4]
    for p in _STOCK:
        files = picked.get(p["model"], [])
        assert files, "no images for %s" % p["model"]
        p["local_images"] = files


_resolve_images()

STOCK = _STOCK
BY_CAT = {}
for _p in STOCK:
    BY_CAT.setdefault(_p["cat"], []).append(_p)
PRODUCT_BY_SLUG = {p["slug"]: p for p in STOCK}

# brand card photo for the homepage / category pages (Nettrix R620 G50 hero)
BRAND_HERO_IMAGE = "p1576_941d3787d248f31223b621adae1e254a.png"

UI = {
    "en": {
        "ext_h": "Nettrix Server Lineup",
        "ext_sub": "Nettrix (宁畅) rack and GPU servers from our official supply lines — "
                   "specifications from the manufacturer's product documentation.",
        "ext_count": "Models listed: {n}",
    },
    "ru": {
        "ext_h": "Линейка серверов Nettrix",
        "ext_sub": "Стоечные и GPU-серверы Nettrix (宁畅) из наших официальных линий поставки — "
                   "характеристики из официальной документации производителя.",
        "ext_count": "Моделей: {n}",
    },
    "fa": {
        "ext_h": "خط سرور نتریکس",
        "ext_sub": "سرورهای رک و GPU نتریکس (宁畅) از مسیر تأمین رسمی — مشخصات بر پایه مستندات رسمی سازنده.",
        "ext_count": "تعداد مدل: {n}",
    },
}


if __name__ == "__main__":
    from collections import Counter
    print("products:", len(STOCK), dict(Counter(p["cat"] for p in STOCK)))
    for p in STOCK:
        print(" ", p["cat"], p["model"], "->", p["local_images"])
