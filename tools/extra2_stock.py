# -*- coding: utf-8 -*-
"""
Two user-requested single models — v8 (Task A items 2-3).

Dell PowerEdge R6515  — specs from the official Dell spec sheet
  (i.dell.com .../poweredge-r6515-spec-sheet.pdf).
HPE ProLiant DL380 Gen10 — specs from the official HPE QuickSpecs
  (a00008180enw). Image reused from the competitor-crawl catalog
  (real DL380 Gen10 photo, clean, no watermark).
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET_BASE = "assets/products_v8"

# source images (downloaded/crawled, cleaned, no watermarks)
R6515_IMG_SRC = os.path.join(ROOT, "ref", "nettrix-crawl", "images",
                             "r6515_cloudninjas.jpg")
DL380_IMG_SRC = os.path.join(
    ROOT, "ref", "competitor-crawl", "jmsd_images",
    "ps197094889-h_pe_proliant_dl380_g10_nas_server_server_dl380_gen10_"
    "rack_server_enterprise_rackmount_server.jpg")

_S_R6515 = [
    ["Form factor", "1U rack server"],
    ["Processor", "1× 2nd or 3rd Gen AMD EPYC processor, up to 64 cores"],
    ["Memory", "16× DDR4 RDIMM (up to 1 TB) or LRDIMM (up to 2 TB), up to 3200 MT/s"],
    ["Storage controllers", "PERC HBA330, H330, H730P, H740P, H840, 12G SAS HBA; software RAID S150"],
    ["Drive bays", "Up to 4× 3.5\" hot-plug SAS/SATA HDD, or up to 10× 2.5\" hot-plug SAS/SATA/NVMe, or up to 8× 2.5\" hot-plug SAS/SATA; optional internal 2× M.2 (BOSS) boot"],
    ["PCIe slots", "Up to 2: 1× PCIe Gen3 x16, 1× PCIe Gen4 x16; up to 2 single-wide GPUs"],
    ["Network", "2× 1GbE embedded; optional LOM riser 2×1GbE, 2×10GbE BASE-T/SFP+ or 2×25GbE SFP28"],
    ["Power supply", "550W Platinum hot-plug PSU; N+1 fan redundancy (up to 6 fans)"],
    ["Management", "iDRAC9 with RESTful API (Redfish), iDRAC Direct, Quick Sync 2; OpenManage portfolio"],
    ["Security", "Cryptographically signed firmware, Secure Boot, Silicon Root of Trust, TPM 1.2/2.0, AMD SME/SEV"],
    ["Operating system", "Windows Server with Hyper-V, Red Hat Enterprise Linux, SUSE Linux Enterprise Server, VMware ESXi, Ubuntu Server LTS, Citrix Hypervisor"],
    ["Dimensions", "42.8 mm (H) × 434.0 mm (W) × 657.25 mm (D)"],
    ["Weight", "16.75 kg"],
]

_S_DL380 = [
    ["Form factor", "2U rack server"],
    ["Processor", "Up to 2× Intel® Xeon® Scalable processors (1st/2nd generation)"],
    ["Memory", "24× DDR4 DIMM slots (12 per processor), HPE SmartMemory supported"],
    ["Drive bays", "8 SFF or 24 SFF (up to 30 SFF with rear cage) or 8 LFF / 12 LFF (up to 19 LFF + 2 SFF); NVMe options up to 20 drives; optional Universal Media Bay"],
    ["Storage controller", "HPE Smart Array S100i SR (embedded SW RAID, 14 SATA ports), E208i-a/E208i-p/E208e-p, P408i-a/P408i-p/P408e-p, P816i-a; Broadcom MegaRAID MR216i/MR416i"],
    ["PCIe slots", "3 standard in the primary riser (with dual M.2 support); up to 8 with optional secondary/tertiary risers; optional double-wide GPU riser"],
    ["Network", "Embedded HPE 1GbE 4-port 331i adapter (depending on model) + 1 FlexibleLOM slot"],
    ["Power supply", "HPE Flex Slot Platinum hot-plug PSUs: 500W, 800W (94/96% efficiency, DC options) or 1600W"],
    ["Fans", "N+1 redundant hot-plug fans (4 standard on 1P, 6 on 2P; high-performance kits available)"],
    ["Management", "HPE iLO 5 with Intelligent Provisioning (standard); iLO Advanced and OneView (optional)"],
    ["Security", "Silicon Root of Trust, Secure Erase, TPM, Trusted Supply Chain option (DL380T)"],
]


def _p(slug, model, title, cat, spec, intro, images):
    return {
        "slug": slug,
        "title": title,
        "model": model,
        "brand": title.split()[0],
        "cat": cat,
        "attrs": {"Brand Name": title.split()[0], "Model Number": model},
        "sku_label": title,
        "tables": [spec],
        "prose": intro,
        "local_images": images,
    }


STOCK = [
    _p("dell-poweredge-r6515-1u-single-socket-amd-server", "PowerEdge R6515",
       "Dell PowerEdge R6515 1U Single-Socket AMD EPYC Rack Server", "servers",
       _S_R6515,
       [("p", "The Dell PowerEdge R6515 is a dense single-socket 1U rack server "
              "delivering dual-socket-class performance with one 2nd or 3rd "
              "Generation AMD EPYC processor (up to 64 cores). Built for "
              "virtualization, HCI, NFV and software-defined workloads, with PCIe "
              "Gen4, NVMe drive options and iDRAC9 lifecycle management."),
        ("h", "Highlights"),
        ("li", "One 2nd/3rd Gen AMD EPYC processor with up to 64 cores"),
        ("li", "16× DDR4 slots — up to 1 TB RDIMM / 2 TB LRDIMM at 3200 MT/s"),
        ("li", "Up to 10× 2.5\" SAS/SATA/NVMe hot-plug drives; BOSS 2× M.2 boot"),
        ("li", "PCIe Gen4 x16 slot, up to 2 single-wide GPUs; 550W Platinum PSU")],
       ["dell-r6515-front.jpg"]),
    _p("hpe-proliant-dl380-gen10-2u-server", "ProLiant DL380 Gen10",
       "HPE ProLiant DL380 Gen10 2U Rack Server", "servers",
       _S_DL380,
       [("p", "The HPE ProLiant DL380 Gen10 is the secure 2U dual-socket industry "
              "standard server: Intel® Xeon® Scalable processors, 24 DIMM slots and "
              "flexible drive-bay options (8/24 SFF, 8/12 LFF, up to 20 NVMe) make it "
              "adaptable for diverse workloads — from containers and cloud to big data "
              "— with silicon root of trust security and HPE iLO 5 management.")],
       ["hpe-dl380-gen10-front.jpg"]),
]

PRODUCT_BY_SLUG = {p["slug"]: p for p in STOCK}


def copy_images():
    """Copy source images into site/assets/products_v8/."""
    dst_dir = os.path.join(ROOT, "site", ASSET_BASE)
    os.makedirs(dst_dir, exist_ok=True)
    for src, name in ((R6515_IMG_SRC, "dell-r6515-front.jpg"),
                      (DL380_IMG_SRC, "hpe-dl380-gen10-front.jpg")):
        dst = os.path.join(dst_dir, name)
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)
    return os.listdir(dst_dir)


if __name__ == "__main__":
    print(STOCK[0]["slug"], STOCK[1]["slug"])
    print(copy_images())
