# PciBarCheck.py
#
# Copyright (C) 2026 MaxWu efipy.core@gmail.com All rights reserved.
#
# GPL-2.0
#
# Description:
#   PCI/PCIe Base Address Register (BAR) & Bridge Window Layout Checker
#   for UEFI Shell environment. Verifies Base & Limit alignment, window
#   containment, and detects address overlaps/collisions.
#

import sys
import argparse
import textwrap

import EfiPy2 as EfiPy
import EfiPy2.MdePkg.IndustryStandard.Pci as pci
from EfiPy2.Lib.PciScanLib import (
    ScanPciDevices,
    BuildPciTree,
    GetDeviceDesc,
    PCI_ACCESS_MCFG,
)
from EfiPy2.Lib.PciConfigurationSpace import BuildPciHeader

# -----------------------------------------------------------------------------
# Helper Utilities
# -----------------------------------------------------------------------------

def FormatSize (Size: int) -> str:
  if Size <= 0:
    return "0B"
  if Size >= 1024 * 1024 * 1024 * 1024:
    return f"{Size // (1024 * 1024 * 1024 * 1024)}T"
  if Size >= 1024 * 1024 * 1024:
    return f"{Size // (1024 * 1024 * 1024)}G"
  if Size >= 1024 * 1024:
    return f"{Size // (1024 * 1024)}M"
  if Size >= 1024:
    return f"{Size // 1024}K"
  return f"{Size}B"

def FormatSizeExact (Size: int) -> str:
  if Size <= 0:
    return "0 Bytes"
  if Size >= 1024 * 1024 * 1024 * 1024 and Size % (1024 * 1024 * 1024 * 1024) == 0:
    return f"{Size // (1024 * 1024 * 1024 * 1024)}TB"
  if Size >= 1024 * 1024 * 1024 and Size % (1024 * 1024 * 1024) == 0:
    return f"{Size // (1024 * 1024 * 1024)}GB"
  if Size >= 1024 * 1024 and Size % (1024 * 1024) == 0:
    return f"{Size // (1024 * 1024)}MB"
  if Size >= 1024 and Size % 1024 == 0:
    return f"{Size // 1024}KB"
  return f"{Size}B"

# -----------------------------------------------------------------------------
# BAR & Bridge Window Extraction & Sizing
# -----------------------------------------------------------------------------

def ProbeBarEndpoint (dev: dict, SafeMode: bool = False) -> list:
  """
  Extract and probe BARs for Type 00 device via MCFG (MMIO).
  Detects both successfully assigned BARs and unassigned BARs (where Base is 0
  due to BIOS allocation failure, but hardware requests capacity like 2TB).
  Returns list of bar dictionaries.
  """
  bars = []
  PciObj = dev["pci_obj"]

  # Skip Host Bridge (Class 06:00): offsets 0x10-0x27 are chipset-specific
  # reserved/internal registers rather than standard PCI BAR0-5.
  if pci.IS_CLASS2 (PciObj, pci.PCI_CLASS_BRIDGE, pci.PCI_CLASS_BRIDGE_HOST):
    return bars

  idx = 0
  while idx < 6:
    bar_name = f"BAR{idx}"
    bar_low  = PciObj.Cfg.Bar[idx]

    # In SafeMode, we can only read Base; if Base is 0, skip
    if SafeMode:
      if bar_low == 0:
        idx += 1
        continue
      is_io = bool (bar_low & 0x01)
      if is_io:
        bars.append ({
          "name": bar_name, "type": "I/O", "is_io": True, "is_64": False,
          "is_pref": False, "base": bar_low & 0xFFFFFFFC, "limit": bar_low & 0xFFFFFFFC,
          "size": 0, "is_unassigned": False, "raw_low": bar_low, "raw_high": 0,
        })
        idx += 1
      else:
        mem_type = (bar_low >> 1) & 0x03
        is_64bit = (mem_type == 0x02)
        is_pref  = bool (bar_low & 0x08)
        if is_64bit and idx < 5:
          bar_high = PciObj.Cfg.Bar[idx + 1]
          base = (bar_high << 32) | (bar_low & 0xFFFFFFF0)
          bars.append ({
            "name": bar_name, "type": "PREF64" if is_pref else "MMIO64",
            "is_io": False, "is_64": True, "is_pref": is_pref,
            "base": base, "limit": base, "size": 0, "is_unassigned": False,
            "raw_low": bar_low, "raw_high": bar_high,
          })
          idx += 2
        else:
          base = bar_low & 0xFFFFFFF0
          bars.append ({
            "name": bar_name, "type": "PREF32" if is_pref else "MMIO32",
            "is_io": False, "is_64": False, "is_pref": is_pref,
            "base": base, "limit": base, "size": 0, "is_unassigned": False,
            "raw_low": bar_low, "raw_high": 0,
          })
          idx += 1
      continue

    # Standard Probe Sizing
    orig_cmd = PciObj.Hdr.Command
    try:
      PciObj.Hdr.Command = orig_cmd & ~(pci.EFI_PCI_COMMAND_IO_SPACE | pci.EFI_PCI_COMMAND_MEMORY_SPACE)

      # 1. Probe low BAR first
      try:
        PciObj.Cfg.Bar[idx] = 0xFFFFFFFF
        mask_low = PciObj.Cfg.Bar[idx]
      finally:
        PciObj.Cfg.Bar[idx] = bar_low

      if mask_low == 0:
        # Hardware does not implement this BAR
        idx += 1
        continue

      is_io = bool (mask_low & 0x01)

      if is_io:
        eff_mask = mask_low & 0xFFFFFFFC
        # Lowest set bit handles both 16-bit and 32-bit I/O decode (PCI spec 6.2.5.1)
        size = (eff_mask & -eff_mask) if eff_mask != 0 else 0
        addr_bits = eff_mask.bit_length ()
        base = bar_low & 0xFFFFFFFC
        is_unassigned = (base == 0 and size > 0)
        limit = (base + size - 1) if (size > 0 and not is_unassigned) else 0

        bars.append ({
          "name": bar_name,
          "type": "I/O",
          "is_io": True,
          "is_64": False,
          "is_pref": False,
          "base": base,
          "limit": limit,
          "size": size,
          "addr_bits": addr_bits,
          "is_unassigned": is_unassigned,
          "raw_low": bar_low,
          "raw_high": 0,
        })
        idx += 1

      else:
        # Memory BAR: determine 32/64 bit from mask_low
        mem_type = (mask_low >> 1) & 0x03
        is_64bit = (mem_type == 0x02)
        is_pref  = bool (mask_low & 0x08)
        base_low = bar_low & 0xFFFFFFF0

        if is_64bit and idx < 5:
          bar_high = PciObj.Cfg.Bar[idx + 1]
          try:
            PciObj.Cfg.Bar[idx + 1] = 0xFFFFFFFF
            mask_high = PciObj.Cfg.Bar[idx + 1]
          finally:
            PciObj.Cfg.Bar[idx + 1] = bar_high

          eff_mask = (((mask_high << 32) | (mask_low & 0xFFFFFFF0))) & 0xFFFFFFFFFFFFFFFF
          # Use lowest set bit so reduced physical address widths (e.g., 39/40/46/48-bit
          # BARs where upper mask bits are hardwired 0) compute the exact BAR size.
          size = (eff_mask & -eff_mask) if eff_mask != 0 else 0
          addr_bits = eff_mask.bit_length ()
          base = (bar_high << 32) | base_low
          is_unassigned = (base == 0 and size > 0)
          limit = (base + size - 1) if (size > 0 and not is_unassigned) else 0

          bars.append ({
            "name": bar_name,
            "type": "PREF64" if is_pref else "MMIO64",
            "is_io": False,
            "is_64": True,
            "is_pref": is_pref,
            "base": base,
            "limit": limit,
            "size": size,
            "addr_bits": addr_bits,
            "is_unassigned": is_unassigned,
            "raw_low": bar_low,
            "raw_high": bar_high,
          })
          idx += 2

        else:
          eff_mask = mask_low & 0xFFFFFFF0
          size = (eff_mask & -eff_mask) if eff_mask != 0 else 0
          addr_bits = eff_mask.bit_length ()
          base = base_low
          is_unassigned = (base == 0 and size > 0)
          limit = (base + size - 1) if (size > 0 and not is_unassigned) else 0

          bars.append ({
            "name": bar_name,
            "type": "PREF32" if is_pref else "MMIO32",
            "is_io": False,
            "is_64": False,
            "is_pref": is_pref,
            "base": base,
            "limit": limit,
            "size": size,
            "addr_bits": addr_bits,
            "is_unassigned": is_unassigned,
            "raw_low": bar_low,
            "raw_high": 0,
          })
          idx += 1
    finally:
      PciObj.Hdr.Command = orig_cmd

  return bars

def ExtractBridgeWindows (dev: dict) -> dict:
  """
  Extract IO, Non-Prefetch Memory, and Prefetchable Memory windows for Type 01 Bridge.
  Captures both valid active windows and disabled/inverted windows (Limit < Base).
  """
  PciObj = dev["pci_obj"]
  cfg    = PciObj.Cfg
  cmd    = PciObj.Hdr.Command
  win    = {}

  # 1. I/O Window
  io_base_raw  = cfg.IoBase
  io_limit_raw = cfg.IoLimit
  io_base  = (io_base_raw & 0xF0) << 8
  io_limit = ((io_limit_raw & 0xF0) << 8) | 0x0FFF
  if (io_base_raw & 0x0F) == 0x01:
    io_base  |= (cfg.IoBaseUpper16 << 16)
    io_limit |= (cfg.IoLimitUpper16 << 16)

  io_decode_en = bool (cmd & pci.EFI_PCI_COMMAND_IO_SPACE)
  if io_base_raw != 0 or io_limit_raw != 0:
    if io_limit >= io_base:
      win["io"] = {
        "base": io_base,
        "limit": io_limit,
        "size": io_limit - io_base + 1,
        "decode_en": io_decode_en,
        "is_inverted": False,
      }
    else:
      # Inverted / Disabled window (Limit < Base)
      win["io"] = {
        "base": io_base,
        "limit": io_limit,
        "size": 0,
        "decode_en": io_decode_en,
        "is_inverted": True,
      }

  # 2. Non-Prefetchable Memory Window (1MB granularity)
  mem_base_raw  = cfg.MemoryBase
  mem_limit_raw = cfg.MemoryLimit
  mem_base  = (mem_base_raw & 0xFFF0) << 16
  mem_limit = ((mem_limit_raw & 0xFFF0) << 16) | 0x000FFFFF
  mem_decode_en = bool (cmd & pci.EFI_PCI_COMMAND_MEMORY_SPACE)

  if mem_base_raw != 0 or mem_limit_raw != 0:
    if mem_limit >= mem_base:
      win["mem"] = {
        "base": mem_base,
        "limit": mem_limit,
        "size": mem_limit - mem_base + 1,
        "decode_en": mem_decode_en,
        "is_inverted": False,
      }
    else:
      win["mem"] = {
        "base": mem_base,
        "limit": mem_limit,
        "size": 0,
        "decode_en": mem_decode_en,
        "is_inverted": True,
      }

  # 3. Prefetchable Memory Window (1MB granularity, 32 or 64 bit)
  pref_base_raw  = cfg.PrefetchableMemoryBase
  pref_limit_raw = cfg.PrefetchableMemoryLimit
  pref_base  = (pref_base_raw & 0xFFF0) << 16
  pref_limit = ((pref_limit_raw & 0xFFF0) << 16) | 0x000FFFFF
  is_64 = (pref_base_raw & 0x0F) == 0x01
  if is_64:
    pref_base  |= (cfg.PrefetchableBaseUpper32 << 32)
    pref_limit |= (cfg.PrefetchableLimitUpper32 << 32)

  if pref_base_raw != 0 or pref_limit_raw != 0:
    if pref_limit >= pref_base:
      win["pref"] = {
        "base": pref_base,
        "limit": pref_limit,
        "size": pref_limit - pref_base + 1,
        "is_64": is_64,
        "decode_en": mem_decode_en,
        "is_inverted": False,
      }
    else:
      win["pref"] = {
        "base": pref_base,
        "limit": pref_limit,
        "size": 0,
        "is_64": is_64,
        "decode_en": mem_decode_en,
        "is_inverted": True,
      }

  return win

# -----------------------------------------------------------------------------
# Topology Tree & Upstream Bridge Association
# -----------------------------------------------------------------------------

def DecorateTopology (devices: list, SafeMode: bool = False) -> None:
  """
  Extracts BARs, Bridge Windows, and assigns upstream bridge references.
  """
  # Map by secondary bus to find upstream bridge
  bridge_by_sec_bus = {}
  for dev in devices:
    dev["bdf_str"] = f"{dev['bus']:02x}:{dev['dev']:02x}.{dev['func']:x}"
    if dev["is_bridge"]:
      dev["windows"] = ExtractBridgeWindows (dev)
      bridge_by_sec_bus[dev["sec_bus"]] = dev
    else:
      dev["windows"] = {}
    dev["bars"] = ProbeBarEndpoint (dev, SafeMode = SafeMode) if not dev["is_bridge"] else []

  # Associate upstream bridge
  for dev in devices:
    dev["upstream_bridge"] = bridge_by_sec_bus.get (dev["bus"], None)

# -----------------------------------------------------------------------------
# Validation & Conflict Checks
# -----------------------------------------------------------------------------

def IsAncestor (ancestor_dev: dict, child_dev: dict) -> bool:
  curr = child_dev.get ("upstream_bridge")
  while curr:
    if curr is ancestor_dev:
      return True
    curr = curr.get ("upstream_bridge")
  return False

def ValidateAllocations (devices: list, SafeMode: bool = False) -> list:
  """
  Performs comprehensive PCI/PCIe boundary and conflict validation:
    1. 4GB boundary crossing check (Base < 4GB, Limit >= 4GB)
    2. Natural alignment check (Base % Size == 0)
    3. Bridge-to-bridge nested window containment (Child inside Parent)
    4. Full upstream ancestor containment check (Endpoint up to Root Port)
    5. Peer bridge-to-bridge window collision check
    6. Unrelated BAR vs Bridge Window collision check
    7. Global BAR-to-BAR overlap check
  Returns list of fail detail messages.
  """
  fail_details = []

  # 0. Mark Bridge Windows with Limit < Base as architecturally DISABLED per PCI Bridge spec
  for dev in devices:
    if dev["is_bridge"] and dev.get ("windows"):
      for w_type in ("io", "mem", "pref"):
        w = dev["windows"].get (w_type)
        if w and w.get ("is_inverted"):
          w["status"] = "DISABLED"

  # 1. 4GB Boundary Crossing Check for Bridge Windows
  for dev in devices:
    if dev["is_bridge"] and dev.get ("windows"):
      for w_type in ("io", "mem", "pref"):
        cw = dev["windows"].get (w_type)
        if cw and cw["size"] > 0 and not cw.get ("is_inverted"):
          if cw["base"] < 0x100000000 and cw["limit"] >= 0x100000000:
            cw["status"] = "FAIL"
            cw["error"] = "Crosses 4GB boundary (Base < 4GB, Limit >= 4GB)"
            msg = f"Bridge {dev['bdf_str']} {w_type.upper()} Window: {cw['error']}"
            if msg not in fail_details:
              fail_details.append (msg)

  # 2. Bridge-to-Bridge Window Containment (Child bridge must fit inside Parent bridge)
  for dev in devices:
    if dev["is_bridge"] and dev.get ("windows"):
      up = dev.get ("upstream_bridge")
      while up:
        up_win = up.get ("windows", {})
        for w_type in ("io", "mem", "pref"):
          cw = dev["windows"].get (w_type)
          if cw and cw["size"] > 0 and not cw.get ("is_inverted"):
            pw = up_win.get (w_type)
            if (not pw or pw.get ("status") == "DISABLED" or pw.get ("is_inverted") or pw.get ("size", 0) == 0) and w_type == "pref":
              pw = up_win.get ("mem")

            if not pw or pw.get ("status") == "DISABLED" or pw.get ("is_inverted") or pw.get ("size", 0) == 0:
              cw["status"] = "FAIL"
              cw["error"] = f"Exceeds Ancestor Bridge {up['bdf_str']}: {w_type.upper()} Window disabled in upstream"
              msg = f"Bridge {dev['bdf_str']} {w_type.upper()} Window [0x{cw['base']:X}-0x{cw['limit']:X}]: {cw['error']}"
              if msg not in fail_details:
                fail_details.append (msg)
            elif not (pw["base"] <= cw["base"] and cw["limit"] <= pw["limit"]):
              cw["status"] = "FAIL"
              cw["error"] = f"Exceeds Ancestor Bridge {up['bdf_str']} Limit (0x{pw['limit']:X})"
              msg = f"Bridge {dev['bdf_str']} {w_type.upper()} Window [0x{cw['base']:X}-0x{cw['limit']:X}] exceeds Ancestor Bridge {up['bdf_str']} window [0x{pw['base']:X}-0x{pw['limit']:X}]"
              if msg not in fail_details:
                fail_details.append (msg)
        up = up.get ("upstream_bridge")

  # 3. BAR Checks: Unassigned check, 4GB Crossing, Alignment, and Upstream Containment
  for dev in devices:
    for bar in dev.get ("bars", []):
      bar["status"] = "PASS"
      bar["error"]  = ""

      # Check Unassigned BAR (BIOS Allocation Failed)
      if bar.get ("is_unassigned"):
        bar["status"] = "FAIL"
        bar["error"]  = f"Unassigned BAR: Hardware requests {FormatSizeExact(bar['size'])}, but Base is 0 (BIOS Allocation Failed)"
        fail_details.append (f"{dev['bdf_str']} {bar['name']}: {bar['error']}")
        continue

      if bar["base"] > 0:
        if bar["size"] > 0:
          # Check 4GB Boundary Crossing
          if bar["base"] < 0x100000000 and bar["limit"] >= 0x100000000:
            bar["status"] = "FAIL"
            bar["error"]  = "Crosses 4GB boundary (Base < 4GB, Limit >= 4GB)"
            fail_details.append (f"{dev['bdf_str']} {bar['name']}: {bar['error']}")

          # Check Natural Alignment
          if bar["base"] % bar["size"] != 0:
            bar["status"] = "FAIL"
            bar["error"]  = f"Misaligned: Base not {FormatSize(bar['size'])} aligned"
            fail_details.append (f"{dev['bdf_str']} {bar['name']}: {bar['error']}")

          # Check Hardware Decode Address Width (e.g. reduced-width 39/40/46/48-bit BARs)
          addr_bits = bar.get ("addr_bits", 0)
          if addr_bits > 0 and bar["limit"] >= (1 << addr_bits):
            bar["status"] = "FAIL"
            bar["error"]  = f"Exceeds BAR {addr_bits}-bit decode width (Max 0x{(1 << addr_bits) - 1:X})"
            fail_details.append (f"{dev['bdf_str']} {bar['name']}: {bar['error']}")

        # Check Full Ancestor Bridge Chain (Base and Limit must fit in Bridge Windows)
        curr_brg = dev.get ("upstream_bridge")
        while curr_brg:
          brg_bdf = curr_brg["bdf_str"]
          brg_win = curr_brg.get ("windows", {})

          if bar["is_io"]:
            io_win = brg_win.get ("io")
            if not io_win or io_win.get ("is_inverted"):
              bar["status"] = "FAIL"
              bar["error"]  = f"Blocked by Ancestor Bridge {brg_bdf}: I/O Window Disabled"
              fail_details.append (f"{dev['bdf_str']} {bar['name']}: {bar['error']}")
              break
            elif not (io_win["base"] <= bar["base"] and bar["limit"] <= io_win["limit"]):
              bar["status"] = "FAIL"
              bar["error"]  = f"Blocked by Ancestor Bridge {brg_bdf} I/O Limit (0x{io_win['limit']:X})"
              fail_details.append (f"{dev['bdf_str']} {bar['name']}: Allocated Base 0x{bar['base']:X}, outside upstream bridge {brg_bdf} I/O window [0x{io_win['base']:X}-0x{io_win['limit']:X}]")
              break

          elif bar["is_pref"]:
            pref_win = brg_win.get ("pref")
            mem_win  = brg_win.get ("mem")
            in_pref  = pref_win and not pref_win.get ("is_inverted") and (pref_win["base"] <= bar["base"] and bar["limit"] <= pref_win["limit"])
            in_mem   = mem_win and not mem_win.get ("is_inverted") and (mem_win["base"] <= bar["base"] and bar["limit"] <= mem_win["limit"])

            if not (in_pref or in_mem):
              bar["status"] = "FAIL"
              limit_ref = pref_win["limit"] if (pref_win and not pref_win.get ("is_inverted")) else (mem_win["limit"] if (mem_win and not mem_win.get ("is_inverted")) else 0)
              bar["error"] = f"Blocked by Ancestor Bridge {brg_bdf} Limit (0x{limit_ref:X})"
              fail_details.append (f"{dev['bdf_str']} {bar['name']}: Allocated Base 0x{bar['base']:X}, outside upstream bridge {brg_bdf} window")
              break

          else:
            # Non-prefetch MMIO
            mem_win = brg_win.get ("mem")
            if not mem_win or mem_win.get ("is_inverted"):
              bar["status"] = "FAIL"
              bar["error"]  = f"Blocked by Ancestor Bridge {brg_bdf}: Non-Prefetch MEM Window Disabled"
              fail_details.append (f"{dev['bdf_str']} {bar['name']}: {bar['error']}")
              break
            elif not (mem_win["base"] <= bar["base"] and bar["limit"] <= mem_win["limit"]):
              bar["status"] = "FAIL"
              bar["error"]  = f"Blocked by Ancestor Bridge {brg_bdf} MEM Limit (0x{mem_win['limit']:X})"
              fail_details.append (f"{dev['bdf_str']} {bar['name']}: Allocated Base 0x{bar['base']:X}, outside upstream bridge {brg_bdf} MEM window [0x{mem_win['base']:X}-0x{mem_win['limit']:X}]")
              break

          curr_brg = curr_brg.get ("upstream_bridge")

  # 4. Collect Active Bridge Windows by space for collision checking
  active_bridge_wins = []
  for dev in devices:
    if dev["is_bridge"] and dev.get ("windows"):
      for w_type in ("io", "mem", "pref"):
        w = dev["windows"].get (w_type)
        if w and w["size"] > 0 and not w.get ("is_inverted"):
          if w_type == "io":
            sp = "io"
          elif w_type == "pref" and w.get ("is_64") and w["base"] >= 0x100000000:
            sp = "mmio64"
          else:
            sp = "mmio32"
          active_bridge_wins.append ({
            "dev": dev,
            "bdf": dev["bdf_str"],
            "type": w_type.upper (),
            "space": sp,
            "base": w["base"],
            "limit": w["limit"],
            "raw_win": w,
          })

  # 5. Peer Bridge-to-Bridge Window Collision Check
  for i in range (len (active_bridge_wins)):
    for j in range (i + 1, len (active_bridge_wins)):
      bw1 = active_bridge_wins[i]
      bw2 = active_bridge_wins[j]
      if bw1["space"] == bw2["space"]:
        # Only check collision if they are not in an ancestor-descendant hierarchy
        if not IsAncestor (bw1["dev"], bw2["dev"]) and not IsAncestor (bw2["dev"], bw1["dev"]):
          ov_s = max (bw1["base"], bw2["base"])
          ov_e = min (bw1["limit"], bw2["limit"])
          if ov_s <= ov_e:
            bw1["raw_win"]["status"] = "FAIL"
            bw2["raw_win"]["status"] = "FAIL"
            bw1["raw_win"]["error"] = f"Collides with Peer Bridge {bw2['bdf']} {bw2['type']} Window [0x{bw2['base']:X}-0x{bw2['limit']:X}]"
            bw2["raw_win"]["error"] = f"Collides with Peer Bridge {bw1['bdf']} {bw1['type']} Window [0x{bw1['base']:X}-0x{bw1['limit']:X}]"
            msg1 = (f"Bridge {bw1['bdf']} {bw1['type']} Window [0x{bw1['base']:X}-0x{bw1['limit']:X}] collides with "
                    f"Peer Bridge {bw2['bdf']} {bw2['type']} Window [0x{bw2['base']:X}-0x{bw2['limit']:X}] in range [0x{ov_s:X}-0x{ov_e:X}]")
            msg2 = (f"Bridge {bw2['bdf']} {bw2['type']} Window [0x{bw2['base']:X}-0x{bw2['limit']:X}] collides with "
                    f"Peer Bridge {bw1['bdf']} {bw1['type']} Window [0x{bw1['base']:X}-0x{bw1['limit']:X}] in range [0x{ov_s:X}-0x{ov_e:X}]")
            if msg1 not in fail_details:
              fail_details.append (msg1)
            if msg2 not in fail_details:
              fail_details.append (msg2)

  # 6. Global BAR Collection & Unrelated BAR vs Bridge Window Collision Check
  all_bars = []
  for dev in devices:
    for bar in dev.get ("bars", []):
      if bar["base"] > 0 and (bar["size"] > 0 or SafeMode):
        if bar["is_io"]:
          space = "io"
        elif bar["is_64"] and bar["base"] >= 0x100000000:
          space = "mmio64"
        else:
          space = "mmio32"
        bar_item = {
          "space": space,
          "dev": dev,
          "bar": bar,
          "base": bar["base"],
          "limit": bar["limit"],
        }
        all_bars.append (bar_item)

        # Check against Bridge Windows that are NOT ancestors of this dev
        for bw in active_bridge_wins:
          if bw["space"] == space:
            if not IsAncestor (bw["dev"], dev):
              if bar["size"] > 0:
                ov_s = max (bar["base"], bw["base"])
                ov_e = min (bar["limit"], bw["limit"])
                is_collision = (ov_s <= ov_e)
              else:
                # In SafeMode (size unknown): check if Base falls inside Bridge Window
                is_collision = (bw["base"] <= bar["base"] <= bw["limit"])

              if is_collision:
                bar["status"] = "FAIL"
                if "colliding_bridges" not in bar:
                  bar["colliding_bridges"] = []
                bar["colliding_bridges"].append (f"Bridge {bw['bdf']} {bw['type']} Window [0x{bw['base']:X}-0x{bw['limit']:X}]")
                bar["error"] = f"Collides with {', '.join(bar['colliding_bridges'])}"

                bw["raw_win"]["status"] = "FAIL"
                if "colliding_bars" not in bw["raw_win"]:
                  bw["raw_win"]["colliding_bars"] = []
                bw["raw_win"]["colliding_bars"].append (f"{dev['bdf_str']} {bar['name']}")

                bar_range_str = f"0x{bar['base']:X}-0x{bar['limit']:X}" if bar["size"] > 0 else f"Base 0x{bar['base']:X}"
                msg = (f"{dev['bdf_str']} {bar['name']} [{bar_range_str}] collides with "
                       f"Peer Bridge {bw['bdf']} {bw['type']} Window [0x{bw['base']:X}-0x{bw['limit']:X}]")
                if msg not in fail_details:
                  fail_details.append (msg)

  # Record bridge window errors and fail details for colliding bridge windows
  for bw in active_bridge_wins:
    raw = bw["raw_win"]
    if raw.get ("colliding_bars"):
      bars_str = ", ".join (raw["colliding_bars"])
      dec_note = " (Decode Enabled)" if raw.get ("decode_en") else " (Decode Disabled)"
      raw["error"] = f"Collides with Peer BAR(s): {bars_str}{dec_note}"
      msg = f"Bridge {bw['bdf']} {bw['type']} Window [0x{bw['base']:X}-0x{bw['limit']:X}]{dec_note} collides with Peer BAR(s): {bars_str}"
      if msg not in fail_details:
        fail_details.append (msg)

  # 7. Global BAR-to-BAR Overlap Check (Requires known sizes)
  for i in range (len (all_bars)):
    for j in range (i + 1, len (all_bars)):
      b1 = all_bars[i]
      b2 = all_bars[j]
      if b1["bar"]["size"] > 0 and b2["bar"]["size"] > 0 and b1["space"] == b2["space"]:
        ov_start = max (b1["base"], b2["base"])
        ov_end   = min (b1["limit"], b2["limit"])
        if ov_start <= ov_end:
          b1["bar"]["status"] = "FAIL"
          b2["bar"]["status"] = "FAIL"
          b1["bar"]["overlap_with"] = f"{b2['dev']['bdf_str']} {b2['bar']['name']}"
          b2["bar"]["overlap_with"] = f"{b1['dev']['bdf_str']} {b1['bar']['name']}"
          b1["bar"]["overlap_range"] = (ov_start, ov_end)
          b2["bar"]["overlap_range"] = (ov_start, ov_end)
          b1["bar"]["error"] = f"Address collision with {b2['dev']['bdf_str']} {b2['bar']['name']} [0x{ov_start:X}-0x{ov_end:X}]"
          b2["bar"]["error"] = f"Address collision with {b1['dev']['bdf_str']} {b1['bar']['name']} [0x{ov_start:X}-0x{ov_end:X}]"
          msg1 = (f"{b1['dev']['bdf_str']} {b1['bar']['name']}: Address collision with "
                  f"{b2['dev']['bdf_str']} {b2['bar']['name']} in range [0x{ov_start:X} - 0x{ov_end:X}]")
          msg2 = (f"{b2['dev']['bdf_str']} {b2['bar']['name']}: Address collision with "
                  f"{b1['dev']['bdf_str']} {b1['bar']['name']} in range [0x{ov_start:X} - 0x{ov_end:X}]")
          if msg1 not in fail_details:
            fail_details.append (msg1)
          if msg2 not in fail_details:
            fail_details.append (msg2)

  return fail_details

# -----------------------------------------------------------------------------
# Mode: Tree View (Topology Tree & BAR Range Hierarchy)
# -----------------------------------------------------------------------------

def PrintDefaultTree (devices: list, line_prefix: str, cont_prefix: str, is_root: bool = False) -> None:
  if not devices:
    if is_root:
      print (line_prefix)
    return

  total = len (devices)
  for idx, dev in enumerate (devices):
    is_last = (idx == total - 1)
    conn = "\\-" if is_last else "+-"

    dev_line_prefix = (line_prefix if (idx == 0 and is_root) else cont_prefix) + conn
    branch_bar      = "  " if is_last else "| "
    dev_cont_prefix = cont_prefix + branch_bar

    bdf_str = dev["bdf_str"]
    desc    = GetDeviceDesc (dev["vid"], dev["did"])

    if dev["is_bridge"]:
      sec = dev["sec_bus"]
      sub = dev["sub_bus"]
      bus_tag = f"-[{sec:02x}-{sub:02x}]--"
      print (f"{dev_line_prefix}{bdf_str}{bus_tag}  {desc}")

      # Print Bridge Windows
      win = dev.get ("windows", {})
      child_indent = dev_cont_prefix + "   "
      if win:
        print (f"{dev_cont_prefix}   |")
        print (f"{dev_cont_prefix}   |==== Bridge Windows " + "=" * 60)
        if "io" in win:
          w = win["io"]
          if w.get ("is_inverted"):
            print (f"{dev_cont_prefix}   |  * I/O Window      : [0x{w['base']:08X} - 0x{w['limit']:08X}] (Disabled) ... [DISABLED]")
          else:
            stat_tag = f" ... [{w.get('status', 'PASS')}]" if w.get('status') == 'FAIL' else ""
            print (f"{dev_cont_prefix}   |  * I/O Window      : [0x{w['base']:08X} - 0x{w['limit']:08X}] ({FormatSizeExact(w['size'])}){stat_tag}")
          if w.get('error'):
            print (f"{dev_cont_prefix}   |       ^^^ ERROR: {w['error']}")
        if "mem" in win:
          w = win["mem"]
          if w.get ("is_inverted"):
            print (f"{dev_cont_prefix}   |  * Non-Prefetch MEM: [0x{w['base']:08X} - 0x{w['limit']:08X}] (Disabled) ... [DISABLED]")
          else:
            stat_tag = f" ... [{w.get('status', 'PASS')}]" if w.get('status') == 'FAIL' else ""
            print (f"{dev_cont_prefix}   |  * Non-Prefetch MEM: [0x{w['base']:08X} - 0x{w['limit']:08X}] ({FormatSizeExact(w['size'])}){stat_tag}")
          if w.get('error'):
            print (f"{dev_cont_prefix}   |       ^^^ ERROR: {w['error']}")
        if "pref" in win:
          w = win["pref"]
          pref_label = "Prefetch MEM64" if w.get("is_64") else "Prefetch MEM32"
          base_fmt = f"0x{w['base']:016X}" if w.get("is_64") else f"0x{w['base']:08X}"
          lim_fmt  = f"0x{w['limit']:016X}" if w.get("is_64") else f"0x{w['limit']:08X}"
          if w.get ("is_inverted"):
            print (f"{dev_cont_prefix}   |  * {pref_label:<16}: [{base_fmt} - {lim_fmt}] (Disabled) ... [DISABLED]")
          else:
            stat_tag = f" ... [{w.get('status', 'PASS')}]" if w.get('status') == 'FAIL' else ""
            print (f"{dev_cont_prefix}   |  * {pref_label:<16}: [{base_fmt} - {lim_fmt}] ({FormatSizeExact(w['size'])}){stat_tag}")
          if w.get('error'):
            print (f"{dev_cont_prefix}   |       ^^^ ERROR: {w['error']}")
        print (f"{dev_cont_prefix}   |=========================================================================")
        print (f"{dev_cont_prefix}   |")

      if dev.get ("children"):
        PrintDefaultTree (dev["children"], child_indent, child_indent, is_root=False)
    else:
      print (f"{dev_line_prefix}{bdf_str}  {desc}")
      # Print BARs
      bars = dev.get ("bars", [])
      bar_count = len (bars)
      for b_idx, bar in enumerate (bars):
        is_bar_last = (b_idx == bar_count - 1)
        b_conn = "\\--" if is_bar_last else "|--"

        if bar.get ("is_unassigned"):
          base_str  = "0x" + ("0" * (16 if bar["is_64"] else 8))
          limit_str = "UNASSIGNED"
          size_str  = f"({FormatSizeExact(bar['size'])} requested)"
          status_tag = "[FAIL]"
        else:
          base_str = f"0x{bar['base']:016X}" if bar["is_64"] else f"0x{bar['base']:08X}"
          limit_str = f"0x{bar['limit']:016X}" if bar["is_64"] else f"0x{bar['limit']:08X}"
          size_str = f"({FormatSizeExact(bar['size'])})" if bar["size"] > 0 else "(Size Unknown: Safe Mode)"
          if bar["status"] == "FAIL":
            status_tag = "[FAIL]"
          elif bar["size"] > 0:
            status_tag = f"[{bar['status']}]"
          else:
            status_tag = "[SAFE]"

        line_info = f"[{bar['name']}] {bar['type']:<9}: [{base_str} - {limit_str}] {size_str}"

        dot_len = max (1, 80 - len (dev_cont_prefix) - len (b_conn) - len (line_info) - len (status_tag) - 3)
        dots = "." * dot_len

        print (f"{dev_cont_prefix}   {b_conn} {line_info} {dots} {status_tag}")
        if bar["status"] == "FAIL" and bar.get ("error"):
          print (f"{dev_cont_prefix}   {' ' * len(b_conn)}      ^^^ ERROR: {bar['error']}")

def PrintFailDetails (fail_details: list, max_width: int = 80) -> None:
  if not fail_details:
    return
  print ("=" * max_width)
  print ("[FAIL DETAILS]")
  for i, msg in enumerate (fail_details, 1):
    prefix = f"{i}. "
    indent = " " * len (prefix)
    wrapped = textwrap.wrap (f"{prefix}{msg}", width = max_width, subsequent_indent = indent)
    for line in wrapped:
      print (line)
  print ("=" * max_width)

def RunTreeView (root_trees: list, fail_details: list, SafeMode: bool = False) -> None:
  print ("=" * 104)
  print (" " * 34 + "PCI Topology & BAR Range Hierarchy")
  if SafeMode:
    print (" " * 28 + "(Safe Mode: Probe Sizing Disabled)")
  print ("=" * 104)

  for root in root_trees:
    Seg     = root["segment"]
    Bus     = root["bus"]
    max_sub = root["max_sub"]
    devices = root["devices"]

    root_prefix = (f"-[{Seg:04x}:{Bus:02x}]---" if max_sub == Bus
                   else f"-[{Seg:04x}:{Bus:02x}-{max_sub:02x}]-")
    root_cont   = " " * len (root_prefix)
    PrintDefaultTree (devices, root_prefix, root_cont, is_root=True)

  print ("-" * 104)
  if fail_details:
    print ("[FAIL DETAILS]")
    for i, msg in enumerate (fail_details, 1):
      prefix = f"{i}. "
      indent = " " * len (prefix)
      wrapped = textwrap.wrap (f"{prefix}{msg}", width = 104, subsequent_indent = indent)
      for line in wrapped:
        print (line)
    if SafeMode:
      print ()
      print ("[NOTE] Safe Mode active: Register probe sizing was skipped.")
      print ("       Only Base addresses and Bridge Windows were verified.")
  elif SafeMode:
    print ("[NOTE] Safe Mode active: Register probe sizing was skipped.")
    print ("       Only Base addresses are displayed. Alignment and exact limits cannot be verified.")
  else:
    print ("[RESULT] All PCI BAR and Bridge window allocations PASSED without conflict.")
  print ("=" * 104)

RunDefaultView = RunTreeView

# -----------------------------------------------------------------------------
# Mode: Map View (80-Columns Allocation & Overlap Map Table)
# -----------------------------------------------------------------------------

def RenderSpaceMap (title: str, space_type: str, devices: list, SafeMode: bool = False) -> None:
  is_64 = (space_type == "mmio64")

  # Setup column widths (exact sum = 80 chars)
  if is_64:
    range_w, size_w, claimed_w, note_w = 41, 6, 18, 12
    addr_fmt = "0x{:016X}"
    hdr_note = " Conflict"
  else:
    range_w, size_w, claimed_w, note_w = 29, 6, 23, 19
    addr_fmt = "0x{:08X}"
    hdr_note = " Conflict / Note"

  sep_line = f"{'-' * range_w}+{'-' * size_w}+{'-' * claimed_w}+{'-' * note_w}"
  header   = f"{' Range (Base - Limit)':<{range_w}}|{' Size':<{size_w}}|{' Claimed By':<{claimed_w}}|{hdr_note:<{note_w}}"

  print ("=" * 80)
  print (title)
  print ("=" * 80)
  print (header)
  print (sep_line)

  # 1. Collect Bridge Windows for this space
  bridges = {}
  for d in devices:
    if d["is_bridge"]:
      w = d.get ("windows", {})
      target_wins = []
      if space_type == "io":
        if "io" in w and w["io"]["size"] > 0 and not w["io"].get ("is_inverted"):
          target_wins.append (("IO", w["io"]))
      elif space_type == "mmio32":
        if "mem" in w and w["mem"]["size"] > 0 and not w["mem"].get ("is_inverted"):
          target_wins.append (("MEM", w["mem"]))
        if "pref" in w and w["pref"]["size"] > 0 and not w["pref"].get ("is_inverted"):
          if not w["pref"].get ("is_64") or w["pref"]["base"] < 0x100000000:
            target_wins.append (("PREF", w["pref"]))
      elif space_type == "mmio64":
        if "pref" in w and w["pref"]["size"] > 0 and not w["pref"].get ("is_inverted"):
          if w["pref"].get ("is_64") and w["pref"]["base"] >= 0x100000000:
            target_wins.append (("PREF64", w["pref"]))

      for w_tag, twin in target_wins:
        win_id = f"{d['bdf_str']}_{w_tag}"
        bridges[win_id] = {
          "dev": d,
          "bdf": d["bdf_str"],
          "w_tag": w_tag,
          "base": twin["base"],
          "limit": twin["limit"],
          "size": twin["size"],
          "status": twin.get ("status", "PASS"),
          "children": [],
          "shadowed": [],
        }

  # 2. Collect Device BARs for this space
  orphan_bars = []
  unassigned_bars = []
  for d in devices:
    for b in d.get ("bars", []):
      if b.get ("is_unassigned"):
        if b["is_io"]:
          bar_sp = "io"
        elif b["is_64"]:
          bar_sp = "mmio64"
        else:
          bar_sp = "mmio32"
        if bar_sp == space_type:
          unassigned_bars.append ({
            "bdf": d["bdf_str"],
            "name": b["name"],
            "size": b["size"],
          })
      elif b["base"] > 0 and (b["size"] > 0 or SafeMode):
        if b["is_io"]:
          bar_sp = "io"
        elif b["is_64"] and b["base"] >= 0x100000000:
          bar_sp = "mmio64"
        else:
          bar_sp = "mmio32"

        if bar_sp == space_type:
          bar_item = {
            "dev": d,
            "bar": b,
            "bdf": d["bdf_str"],
            "name": b["name"],
            "base": b["base"],
            "limit": b["limit"],
            "size": b["size"],
            "status": b["status"] if b["status"] == "FAIL" else ("PASS" if not SafeMode else "SAFE"),
            "overlap_with": b.get ("overlap_with"),
          }

          up_brg = d.get ("upstream_bridge")
          up_bdf = up_brg["bdf_str"] if up_brg else None
          placed = False

          # Check if belongs to upstream bridge window
          if up_bdf:
            for win_id, brg_data in bridges.items ():
              if brg_data["bdf"] == up_bdf:
                if brg_data["base"] <= bar_item["base"] and bar_item["limit"] <= brg_data["limit"]:
                  brg_data["children"].append (bar_item)
                  placed = True
                  break

          # Check if this BAR falls inside an existing bridge window (Collision / Overlap / Shadowed)
          if not placed:
            cand_bridges = sorted (bridges.values (), key = lambda x: x["size"])
            for brg_data in cand_bridges:
              if brg_data["base"] <= bar_item["base"] and bar_item["limit"] <= brg_data["limit"]:
                brg_data["shadowed"].append (bar_item)
                placed = True
                break

          if not placed:
            orphan_bars.append (bar_item)

  if not bridges and not orphan_bars and not unassigned_bars:
    empty_row = f"{' (None)':<{range_w}}|{' -':<{size_w}}|{' (None)':<{claimed_w}}|{' PASS':<{note_w}}"
    print (empty_row)
    print ()
    return

  # 3. Sort items
  top_items = []
  for brg in bridges.values ():
    shadow_tags = []
    for s_bar in brg["shadowed"]:
      tag_idx = len (shadow_tags) + 1
      s_bar["shadow_tag"] = f"[{tag_idx}]"
      shadow_tags.append (f"[{tag_idx}]")

    if shadow_tags:
      brg["note"] = f"! FAIL {''.join(shadow_tags)}"
    elif brg["status"] == "FAIL":
      brg["note"] = "! FAIL"
    else:
      brg["note"] = "PASS"

    sub_bars = brg["children"] + brg["shadowed"]
    sub_bars.sort (key = lambda x: (x["base"], x["limit"]))
    brg["sub_bars"] = sub_bars
    top_items.append (("bridge", brg["base"], brg))

  for ob in orphan_bars:
    top_items.append (("bar", ob["base"], ob))

  top_items.sort (key = lambda x: x[1])

  # 4. Render Table Rows
  for item_type, _, item in top_items:
    if item_type == "bridge":
      brg = item
      r_str = f" {addr_fmt.format(brg['base'])} - {addr_fmt.format(brg['limit'])}"
      sz_str = FormatSizeExact (brg["size"])
      tag_suffix = f" {brg['w_tag']}" if brg.get ("w_tag") == "PREF" else " Window"
      cl_str = f"Bridge {brg['bdf']}{tag_suffix}" if not is_64 else f"Bridge {brg['bdf']}"
      note_str = brg["note"]
      print (f"{r_str:<{range_w}}|{sz_str:>{size_w - 1}} | {cl_str:<{claimed_w - 1}}| {note_str:<{note_w - 1}}")

      for sub in brg["sub_bars"]:
        if "shadow_tag" in sub:
          sub_note = f"! {sub['shadow_tag']} Shadowed"
        elif sub["status"] == "FAIL":
          sub_note = "! FAIL Overlap" if sub.get ("overlap_with") else "! FAIL"
        else:
          sub_note = sub["status"]

        if sub["size"] > 0:
          sub_range = f"   {addr_fmt.format(sub['base'])} - {addr_fmt.format(sub['limit'])}" if not is_64 else f"  {addr_fmt.format(sub['base'])} - {addr_fmt.format(sub['limit'])}"
          sub_sz    = FormatSizeExact (sub["size"])
        else:
          sub_range = f"   {addr_fmt.format(sub['base'])} (Base)" if not is_64 else f"  {addr_fmt.format(sub['base'])} (Base)"
          sub_sz    = "-"

        sub_cl = f"Device {sub['bdf']} {sub['name']}" if not is_64 else f"Dev {sub['bdf']} {sub['name']}"
        print (f"{sub_range:<{range_w}}|{sub_sz:>{size_w - 1}} | {sub_cl:<{claimed_w - 1}}| {sub_note:<{note_w - 1}}")

    else:
      b = item
      if b["size"] > 0:
        b_range = f" {addr_fmt.format(b['base'])} - {addr_fmt.format(b['limit'])}"
        b_sz    = FormatSizeExact (b["size"])
      else:
        b_range = f" {addr_fmt.format(b['base'])} (Base)"
        b_sz    = "-"

      b_cl = f"Device {b['bdf']} {b['name']}" if not is_64 else f"Dev {b['bdf']} {b['name']}"
      if b["status"] == "FAIL":
        b_note = "! FAIL Overlap" if b.get ("overlap_with") else "! FAIL"
      else:
        b_note = b["status"]

      print (f"{b_range:<{range_w}}|{b_sz:>{size_w - 1}} | {b_cl:<{claimed_w - 1}}| {b_note:<{note_w - 1}}")

  # 5. Render Unassigned BARs
  if unassigned_bars:
    print (sep_line)
    for ub in unassigned_bars:
      r_str = f" 0x{'0' * (16 if is_64 else 8)} (Unassigned)"
      sz_str = FormatSizeExact (ub["size"])
      cl_str = f"Device {ub['bdf']} {ub['name']}" if not is_64 else f"Dev {ub['bdf']} {ub['name']}"
      note_str = "! NO_ALLOC"
      print (f"{r_str:<{range_w}}|{sz_str:>{size_w - 1}} | {cl_str:<{claimed_w - 1}}| {note_str:<{note_w - 1}}")

  print ()

def RunMapView (devices: list, fail_details: list = None, SafeMode: bool = False) -> None:
  print (" " * 20 + "PCI ALLOCATION & OVERLAP MAP TABLE")
  if SafeMode:
    print (" " * 21 + "(Safe Mode: Base Address Mapping Only)")
  print ()
  RenderSpaceMap ("[1] 32-bit MMIO Allocation & Overlap Map", "mmio32", devices, SafeMode = SafeMode)
  RenderSpaceMap ("[2] Above 4GB MMIO Allocation & Overlap Map", "mmio64", devices, SafeMode = SafeMode)
  RenderSpaceMap ("[3] I/O Port Allocation & Overlap Map", "io", devices, SafeMode = SafeMode)

  PrintFailDetails (fail_details, max_width = 80)

# -----------------------------------------------------------------------------
# Main Entry Point
# -----------------------------------------------------------------------------

def main ():
  parser = argparse.ArgumentParser (
    description = "PCI BAR & Bridge Window Layout and Conflict Checker for UEFI Shell (MCFG/MMIO)."
  )
  parser.add_argument (
    "-t", "--tree",
    action  = "store_true",
    help    = "Display PCI Topology Tree & BAR Range Hierarchy view."
  )
  parser.add_argument (
    "-m", "--map",
    action  = "store_true",
    help    = "Display Allocation & Overlap Map table view (Default mode)."
  )
  parser.add_argument (
    "-s", "--segment",
    type    = int,
    default = 0,
    help    = "Specific PCI Segment Group Number (default: 0)."
  )
  parser.add_argument (
    "--safe",
    action  = "store_true",
    help    = "Safe read-only mode (skips probe write sizing)."
  )

  args = parser.parse_args ()

  # Scan devices via MCFG (MMIO)
  devices = ScanPciDevices (AccessMode = PCI_ACCESS_MCFG, Segment = args.segment)
  if not devices:
    print ("No PCI devices found in MCFG table.")
    return 1

  # Decorate topology and probe BAR sizes
  DecorateTopology (devices, SafeMode = args.safe)

  # Validate
  fail_details = ValidateAllocations (devices, SafeMode = args.safe)

  if args.tree:
    root_trees = BuildPciTree (DeviceList = devices, AccessMode = PCI_ACCESS_MCFG, Segment = args.segment)
    RunTreeView (root_trees, fail_details = fail_details, SafeMode = args.safe)
  else:
    # Default is Map view (handles both default no-flag and -m / --map)
    RunMapView (devices, fail_details = fail_details, SafeMode = args.safe)

  return 0 if not fail_details else 1

if __name__ == '__main__':
  sys.exit (main ())

