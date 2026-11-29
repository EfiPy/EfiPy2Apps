# EdidViewer.py
#
#   part of EfiPy2
#
# Copyright (C) 2026 MaxWu efipy.core@gmail.com
#   GPL-2.0
#

import sys
import copy
import EfiPy2 as EfiPy
from EfiPy2.MdePkg.Protocol.EdidDiscovered import gEfiEdidDiscoveredProtocolGuid, EFI_EDID_DISCOVERED_PROTOCOL
from EfiPy2.MdePkg.Protocol.EdidActive import gEfiEdidActiveProtocolGuid, EFI_EDID_ACTIVE_PROTOCOL
from EfiPy2.MdePkg.Protocol.EdidOverride import (
    gEfiEdidOverrideProtocolGuid,
    EFI_EDID_OVERRIDE_PROTOCOL,
    EFI_EDID_OVERRIDE_DONT_OVERRIDE,
    EFI_EDID_OVERRIDE_ENABLE_HOT_PLUG,
)
from EfiPy2.MdePkg.Protocol.DevicePathEfiPy import EFI_DEVICE_PATH_PROTOCOL, gEfiDevicePathProtocolGuid
from EfiPy2.MdePkg.Protocol.PciIo import gEfiPciIoProtocolGuid, EFI_PCI_IO_PROTOCOL, EfiPciIoWidthUint32
from EfiPy2.Lib.HexDump import HexDump
from EfiPy2.Lib.StructDump import DumpStruct
from EfiPy2.Lib.Edid import EdidStruct, DetailedTiming
from EfiPy2.Lib.CtaExtension import (
    CtaExtensionHeader,
    CtaDataBlockHeader,
    CtaDataBlockVideo,
    AudioBitRateFormat,
    CtaDataBlockAudioBody,
    SpeakerAllocPayload,
    Hdmi14Features,
)

def GetDevicePathStr (Handle):
  """Retrieve human-readable Device Path string from handle."""
  TmpDevPath = EfiPy.PVOID ()
  Status = EfiPy.gBS.HandleProtocol (
                       Handle,
                       EfiPy.byref (gEfiDevicePathProtocolGuid),
                       EfiPy.byref (TmpDevPath))
  if EfiPy.EFI_ERROR (Status):
    return None
  DevicePath = EfiPy.cast (TmpDevPath, EfiPy.POINTER (EFI_DEVICE_PATH_PROTOCOL))[0]
  return f"{DevicePath}"

def BuildPciMap ():
  """Build a dictionary mapping DevicePath strings to (BdfStr) for all PCI devices."""
  PciMap = {}
  HandleCount  = EfiPy.UINTN ()
  HandleBuffer = EfiPy.POINTER (EfiPy.EFI_HANDLE) ()

  Status = EfiPy.gBS.LocateHandleBuffer (
                       EfiPy.ByProtocol,
                       EfiPy.byref (gEfiPciIoProtocolGuid),
                       None,
                       EfiPy.byref (HandleCount),
                       EfiPy.byref (HandleBuffer))

  if EfiPy.EFI_ERROR (Status):
    return PciMap

  if HandleCount.value == 0:
    if HandleBuffer:
      EfiPy.gBS.FreePool (HandleBuffer)
    return PciMap

  for i in range (HandleCount.value):
    PciHandle = HandleBuffer[i]
    TempPointer = EfiPy.PVOID ()
    Status = EfiPy.gBS.HandleProtocol (
                         PciHandle,
                         EfiPy.byref (gEfiPciIoProtocolGuid),
                         EfiPy.byref (TempPointer))
    if EfiPy.EFI_ERROR (Status):
      continue

    PciIoPtr = EfiPy.cast (TempPointer, EfiPy.POINTER (EFI_PCI_IO_PROTOCOL))
    PciIo    = PciIoPtr[0]

    Seg, Bus, Dev, Func = EfiPy.UINTN (0), EfiPy.UINTN (0), EfiPy.UINTN (0), EfiPy.UINTN (0)
    PciIo.GetLocation (PciIoPtr, EfiPy.byref (Seg), EfiPy.byref (Bus), EfiPy.byref (Dev), EfiPy.byref (Func))

    BdfStr = f"{Seg.value:04X}:{Bus.value:02X}:{Dev.value:02X}.{Func.value:X}"

    # Try reading VendorID / DeviceID to resolve human-readable name
    Val32 = EfiPy.UINT32 (0)
    Status = PciIo.Pci.Read (PciIoPtr, EfiPciIoWidthUint32, 0x00, 1, EfiPy.byref (Val32))
    DevDesc = ""
    if not EfiPy.EFI_ERROR (Status):
      Vid = Val32.value & 0xFFFF
      Did = (Val32.value >> 16) & 0xFFFF
      try:
        import pciids
        VName, DDict = pciids.PciIds.get (Vid, (f"Vendor {Vid:04x}", {}))
        DName, _     = DDict.get (Did, (f"Device {Did:04x}", {}))
        DevDesc = f" ({VName} {DName} [{Vid:04x}:{Did:04x}])"
      except Exception:
        DevDesc = f" [{Vid:04x}:{Did:04x}]"

    # Get DevicePath of this PCI controller
    DevPathStr = GetDevicePathStr (PciHandle)
    if DevPathStr:
      PciMap[DevPathStr] = f"{BdfStr}{DevDesc}"

  EfiPy.gBS.FreePool (HandleBuffer)
  return PciMap

def ResolveBdf (Handle, EdidDevPath, PciMap):
  """Resolve PCI BDF from handle directly or by matching Device Path prefix."""
  # 1. Direct PciIo on this handle
  TempPointer = EfiPy.PVOID ()
  Status = EfiPy.gBS.HandleProtocol (
                       Handle,
                       EfiPy.byref (gEfiPciIoProtocolGuid),
                       EfiPy.byref (TempPointer))
  if not EfiPy.EFI_ERROR (Status):
    PciIoPtr = EfiPy.cast (TempPointer, EfiPy.POINTER (EFI_PCI_IO_PROTOCOL))
    PciIo    = PciIoPtr[0]
    Seg, Bus, Dev, Func = EfiPy.UINTN (0), EfiPy.UINTN (0), EfiPy.UINTN (0), EfiPy.UINTN (0)
    PciIo.GetLocation (PciIoPtr, EfiPy.byref (Seg), EfiPy.byref (Bus), EfiPy.byref (Dev), EfiPy.byref (Func))
    return f"{Seg.value:04X}:{Bus.value:02X}:{Dev.value:02X}.{Func.value:X}"

  # 2. Match against PciMap using longest matching prefix
  if EdidDevPath and PciMap:
    BestMatch = None
    BestLen   = 0
    for PciDevPath, BdfInfo in PciMap.items ():
      if EdidDevPath == PciDevPath or EdidDevPath.startswith (PciDevPath + "/"):
        if len (PciDevPath) > BestLen:
          BestMatch = BdfInfo
          BestLen   = len (PciDevPath)
    if BestMatch:
      return BestMatch

  return None

def CheckEdidOverride (ChildHandle):
  """Query EFI_EDID_OVERRIDE_PROTOCOL to check if platform overrides EDID for this display handle."""
  TmpOverride = EfiPy.PVOID ()
  # 1. Try handle protocol on ChildHandle
  Status = EfiPy.gBS.HandleProtocol (
                       ChildHandle,
                       EfiPy.byref (gEfiEdidOverrideProtocolGuid),
                       EfiPy.byref (TmpOverride))
  # 2. If not on ChildHandle, locate globally
  if EfiPy.EFI_ERROR (Status):
    Status = EfiPy.gBS.LocateProtocol (
                         EfiPy.byref (gEfiEdidOverrideProtocolGuid),
                         None,
                         EfiPy.byref (TmpOverride))
  if EfiPy.EFI_ERROR (Status) or not TmpOverride:
    return None

  try:
    OverrideProto = EfiPy.cast (TmpOverride, EfiPy.POINTER (EFI_EDID_OVERRIDE_PROTOCOL))[0]
    if not OverrideProto.GetEdid:
      return None

    Attributes = EfiPy.UINT32 (0)
    EdidSize   = EfiPy.UINTN (0)
    EdidPtr    = EfiPy.POINTER (EfiPy.UINT8) ()

    Status = OverrideProto.GetEdid (
                             EfiPy.byref (OverrideProto),
                             EfiPy.byref (ChildHandle),
                             EfiPy.byref (Attributes),
                             EfiPy.byref (EdidSize),
                             EfiPy.byref (EdidPtr))

    if EfiPy.EFI_ERROR (Status):
      return None

    AttrList = []
    if Attributes.value & EFI_EDID_OVERRIDE_DONT_OVERRIDE:
      AttrList.append ("DontOverride")
    if Attributes.value & EFI_EDID_OVERRIDE_ENABLE_HOT_PLUG:
      AttrList.append ("EnableHotPlug")
    AttrStr = f" ({', '.join (AttrList)})" if AttrList else ""

    if EdidSize.value > 0 and EdidPtr:
      return f"Present ({EdidSize.value} Bytes){AttrStr}"
    else:
      return f"None / Don't Override{AttrStr}"
  except Exception:
    return None

def GetEdidHandles (ProtocolGuid = gEfiEdidDiscoveredProtocolGuid):
  """Locate all handles supporting specified EDID protocol and safely free HandleBuffer."""
  HandleCount  = EfiPy.UINTN ()
  HandleBuffer = EfiPy.POINTER (EfiPy.EFI_HANDLE) ()

  Status = EfiPy.gBS.LocateHandleBuffer (
                       EfiPy.ByProtocol,
                       EfiPy.byref (ProtocolGuid),
                       None,
                       EfiPy.byref (HandleCount),
                       EfiPy.byref (HandleBuffer))

  if EfiPy.EFI_ERROR (Status):
    return []

  if HandleCount.value == 0:
    if HandleBuffer:
      EfiPy.gBS.FreePool (HandleBuffer)
    return []

  Handles = [HandleBuffer[i] for i in range (HandleCount.value)]
  EfiPy.gBS.FreePool (HandleBuffer)
  return Handles

# Backward compatibility alias
GetEditHandle = GetEdidHandles

def GetEdidProtocols (Handles, ProtocolGuid = gEfiEdidDiscoveredProtocolGuid):
  """Retrieve protocol instances and associated Handle info."""
  PciMap = BuildPciMap ()
  Protocols = []
  for Handle in Handles:
    TmpProtocol = EfiPy.PVOID ()

    Status = EfiPy.gBS.HandleProtocol (
                         Handle,
                         EfiPy.byref (ProtocolGuid),
                         EfiPy.byref (TmpProtocol))

    if EfiPy.EFI_ERROR (Status):
      continue

    EdidProto  = EfiPy.cast (TmpProtocol, EfiPy.POINTER (EFI_EDID_DISCOVERED_PROTOCOL))[0]
    DevPathStr = GetDevicePathStr (Handle)
    BdfStr     = ResolveBdf (Handle, DevPathStr, PciMap)
    Protocols.append ((EdidProto, Handle, DevPathStr, BdfStr))
  
  return Protocols

def DecodePnpId (MfgId):
  """Decode 16-bit compressed PNP manufacturer ID into 3 ASCII uppercase letters."""
  Char1Int = (MfgId >> 2) & 0x1F
  Char2Int = ((MfgId << 3) & 0x18) | ((MfgId >> 13) & 0x07)
  Char3Int = (MfgId >> 8) & 0x1F
  return chr (0x40 + Char1Int) + chr (0x40 + Char2Int) + chr (0x40 + Char3Int)

def ParseDetailedTiming (Dtd):
  """Parse a DetailedTiming object, returns (PixelClockHz, hActive, TrueVActive, ScanMode, RefreshRate) or None."""
  if Dtd.PixelData.PixelClock == 0:
    return None

  hActive = Dtd.PixelData.hActiveLow + (Dtd.PixelData.hActiveHigh << 8)
  hBlank  = Dtd.PixelData.hBlankLow  + (Dtd.PixelData.hBlankHigh  << 8)
  hTotal  = hActive + hBlank

  vActive = Dtd.PixelData.vActiveLow + (Dtd.PixelData.vActiveHigh << 8)
  vBlank  = Dtd.PixelData.vBlankLow  + (Dtd.PixelData.vBlankHigh  << 8)
  vTotal  = vActive + vBlank

  PixelClock = Dtd.PixelData.PixelClock * 10000
  IsInterlaced = (Dtd.PixelData.Interlaced == 1)

  if hTotal > 0 and vTotal > 0:
    if IsInterlaced:
      TrueVActive = vActive * 2
      RefreshRate = round (PixelClock / (hTotal * vTotal))
      ScanMode    = 'i'
    else:
      TrueVActive = vActive
      RefreshRate = round (PixelClock / (hTotal * vTotal))
      ScanMode    = 'p'
    return PixelClock, hActive, TrueVActive, ScanMode, RefreshRate
  return None

def ExtractMonitorDescriptors (EdidObj):
  """Parse 4 Detailed Timing blocks for monitor name, serial string, native timing, and other DTDs."""
  MonitorName   = None
  SerialString  = None
  NativeTiming  = None
  OtherTimings  = []

  for DtdIdx in range (4):
    Dtd = EdidObj.DetailedTimings[DtdIdx]
    
    # Check if this descriptor is a Monitor Descriptor (PixelClock == 0)
    if Dtd.PixelData.PixelClock == 0:
      DescType = Dtd.MonitorData.Type
      RawData  = bytes (Dtd.MonitorData.Data)

      # 0xFC: Monitor Name (ASCII)
      if DescType == 0xFC:
        NameText = RawData.decode ('ascii', errors = 'ignore').split ('\n')[0].strip ('\0 ')
        if NameText:
          MonitorName = NameText

      # 0xFF: Monitor Serial Number (ASCII)
      elif DescType == 0xFF:
        SnText = RawData.decode ('ascii', errors = 'ignore').split ('\n')[0].strip ('\0 ')
        if SnText:
          SerialString = SnText

    elif Dtd.PixelData.PixelClock > 0:
      # Found valid detailed timing descriptor
      Timing = ParseDetailedTiming (Dtd)
      if Timing:
        PixelClock, hActive, TrueVActive, ScanMode, RefreshRate = Timing
        if NativeTiming is None:
          NativeTiming = (hActive, TrueVActive, ScanMode, RefreshRate)
        else:
          OtherTimings.append ((hActive, TrueVActive, ScanMode, RefreshRate, PixelClock))

  return MonitorName, SerialString, NativeTiming, OtherTimings

def DecodeEstablishedTimings (EdidObj):
  """Decode Established Timings I, II, and Manufacturer's timings (Bytes 35-37)."""
  EstBytes = bytes (EdidObj.EstablishedTimings)
  if len (EstBytes) < 3:
    return []

  B1, B2, B3 = EstBytes[0], EstBytes[1], EstBytes[2]
  Timings = []

  # Established Timings I (Byte 35)
  if B1 & 0x80: Timings.append ("720x400@70Hz")
  if B1 & 0x40: Timings.append ("720x400@88Hz")
  if B1 & 0x20: Timings.append ("640x480@60Hz")
  if B1 & 0x10: Timings.append ("640x480@67Hz")
  if B1 & 0x08: Timings.append ("640x480@72Hz")
  if B1 & 0x04: Timings.append ("640x480@75Hz")
  if B1 & 0x02: Timings.append ("800x600@56Hz")
  if B1 & 0x01: Timings.append ("800x600@60Hz")

  # Established Timings II (Byte 36)
  if B2 & 0x80: Timings.append ("800x600@72Hz")
  if B2 & 0x40: Timings.append ("800x600@75Hz")
  if B2 & 0x20: Timings.append ("832x624@75Hz")
  if B2 & 0x10: Timings.append ("1024x768@87Hz(i)")
  if B2 & 0x08: Timings.append ("1024x768@60Hz")
  if B2 & 0x04: Timings.append ("1024x768@70Hz")
  if B2 & 0x02: Timings.append ("1024x768@75Hz")
  if B2 & 0x01: Timings.append ("1280x1024@75Hz")

  # Manufacturer's Timings (Byte 37)
  if B3 & 0x80: Timings.append ("1152x870@75Hz")

  return Timings

def DecodeStandardTimings (EdidObj):
  """Decode 8 Standard Timing descriptors (Bytes 38-53)."""
  Timings = []
  for i in range (8):
    St = EdidObj.StandardTimings[i]
    hSizeRaw = int (St.HorizontalSize)
    vFreqRaw = int (St.VerticalFrequence)
    arRaw    = int (St.AspectRatio)

    # 0x01 0x01 indicates an unused standard timing slot
    if hSizeRaw == 1 and (vFreqRaw == 1 or (vFreqRaw == 0 and arRaw == 0)):
      continue
    if hSizeRaw == 0:
      continue

    hRes = (hSizeRaw + 31) * 8
    refresh = vFreqRaw + 60

    # Aspect Ratio: 00=16:10, 01=4:3, 10=5:4, 11=16:9
    if arRaw == 0:
      if EdidObj.Version > 1 or (EdidObj.Version == 1 and EdidObj.Revision >= 3):
        vRes = (hRes * 10) // 16
      else:
        vRes = hRes
    elif arRaw == 1:
      vRes = (hRes * 3) // 4
    elif arRaw == 2:
      vRes = (hRes * 4) // 5
    elif arRaw == 3:
      vRes = (hRes * 9) // 16
    else:
      vRes = 0

    if vRes > 0:
      Timings.append (f"{hRes}x{vRes}@{refresh}Hz")

  return Timings

def DetectVideoInterface (EdidObj, EdidBuff, NumExtensions):
  """Detect interface type (VGA/Analog, DVI, HDMI, DisplayPort) from Byte 14h and CTA-861 VSDB."""
  RawInput  = EdidObj.Input.VideoInputRaw
  IsDigital = (RawInput & 0x80) != 0

  if not IsDigital:
    # Analog Interface (VGA / RGB)
    SyncList = []
    if RawInput & 0x08: SyncList.append ("Separate")
    if RawInput & 0x04: SyncList.append ("Composite")
    if RawInput & 0x02: SyncList.append ("SyncOnGreen")
    SyncStr = f" ({', '.join (SyncList)} Sync)" if SyncList else ""
    return f"Analog (VGA / RGB){SyncStr}"

  # Digital Interface
  InterfaceStr = "Digital"
  BitDepthStr  = ""

  # EDID 1.4 Digital Video Interface Standard (Bits 3..0)
  if EdidObj.Version > 1 or (EdidObj.Version == 1 and EdidObj.Revision >= 4):
    VInterface  = RawInput & 0x0F
    BitDepth    = (RawInput >> 4) & 0x07
    BitDepthMap = {
      0: "Undefined bpc", 1: "6 bpc", 2: "8 bpc", 3: "10 bpc",
      4: "12 bpc", 5: "14 bpc", 6: "16 bpc"
    }
    BitDepthStr = f", {BitDepthMap.get (BitDepth, 'Unknown bpc')}"

    InterfaceMap = {
      0x00: "Digital (Undefined)",
      0x01: "DVI",
      0x02: "HDMI-a",
      0x03: "HDMI-b",
      0x04: "MDDI",
      0x05: "DisplayPort"
    }
    InterfaceStr = InterfaceMap.get (VInterface, f"Digital (0x{VInterface:X})")
  else:
    # EDID 1.2 / 1.3
    if RawInput & 0x01:
      InterfaceStr = "Digital (DFP 1.x compatible / DVI)"
    else:
      InterfaceStr = "Digital (DVI / HDMI)"

  # Check CTA-861 Extension for HDMI Vendor-Specific Data Block (VSDB)
  HasHdmiVsdb = False
  HdmiVer = ""
  for ExtIdx in range (1, NumExtensions + 1):
    BlockOffset = ExtIdx * 128
    if EdidBuff[BlockOffset] == 0x02:  # CTA-861
      CtaHeader = CtaExtensionHeader.from_address (EfiPy.addressof (EdidBuff) + BlockOffset)
      DbcEnd = 127 if CtaHeader.DtdBeginOffset == 0 else min (int (CtaHeader.DtdBeginOffset), 127)
      DbcOff = 4
      while DbcOff < DbcEnd:
        if EdidBuff[BlockOffset + DbcOff] == 0:
          break
        DbcHdr = CtaDataBlockHeader.from_address (EfiPy.addressof (EdidBuff) + BlockOffset + DbcOff)
        DataLen = DbcHdr.DataBlockByte
        if DbcOff + 1 + DataLen > DbcEnd:
          break
        # Tag 3: Vendor-Specific Data Block
        if DbcHdr.BlockTypeTag == 3 and DataLen >= 3:
          Oui0 = EdidBuff[BlockOffset + DbcOff + 1]
          Oui1 = EdidBuff[BlockOffset + DbcOff + 2]
          Oui2 = EdidBuff[BlockOffset + DbcOff + 3]
          Oui  = (Oui2 << 16) | (Oui1 << 8) | Oui0
          if Oui == 0x000C03:
            HasHdmiVsdb = True
            HdmiVer = "HDMI 1.4b"
          elif Oui == 0xC45DD8:
            HasHdmiVsdb = True
            HdmiVer = "HDMI 2.0/2.1"
        DbcOff += DataLen + 1

  if HasHdmiVsdb:
    if InterfaceStr in ("Digital (DVI / HDMI)", "Digital (Undefined)"):
      InterfaceStr = f"Digital ({HdmiVer})"
    else:
      InterfaceStr = f"{InterfaceStr} ({HdmiVer})"

  return f"{InterfaceStr}{BitDepthStr}"

def DumpEdid (EdidItem, Verbose = False, HexDumpMode = False, IsActiveProtocol = False):
  """Parse and dump EDID information. EdidItem can be EdidProtocol or (EdidProtocol, Handle, DevPath, BdfStr)."""
  if isinstance (EdidItem, tuple):
    if len (EdidItem) >= 4:
      EdidProtocol, Handle, DevPath, BdfStr = EdidItem[:4]
    else:
      EdidProtocol, Handle, DevPath = EdidItem[:3]
      BdfStr = None
  else:
    EdidProtocol, Handle, DevPath, BdfStr = EdidItem, None, None, None

  if EdidProtocol.SizeOfEdid < 128 or not EdidProtocol.Edid:
    print ("Error: Invalid EDID buffer size (< 128 Bytes) or null pointer.")
    return

  if EdidProtocol.SizeOfEdid % 128 != 0:
    print (f"[WARNING] EDID buffer size ({EdidProtocol.SizeOfEdid} Bytes) is not a multiple of 128!")

  EdidBuff = EfiPy.cast (EdidProtocol.Edid, EfiPy.POINTER (EfiPy.UINT8 * EdidProtocol.SizeOfEdid)).contents
  EdidObj  = EdidStruct.from_buffer (EdidBuff)

  # 1. Header Validation
  if EdidObj.Header.Uint64 != 0x00FFFFFFFFFFFF00:
    print (f'Invalid EDID header 0x{EdidObj.Header.Uint64:016X}, Ignore parsing')
    return

  # 2. Base Checksum Verification
  BaseChecksum = sum (EdidBuff[:128]) & 0xFF
  ChecksumStatus = "OK" if BaseChecksum == 0 else f"FAIL (0x{BaseChecksum:02X})"

  print ("==================================================================")
  if DevPath:
    print (f'Device Path:         {DevPath}')
  if BdfStr:
    print (f'PCI BDF:             {BdfStr}')

  ProtoName = "Active" if IsActiveProtocol else "Discovered"
  print (f'EDID Protocol:       EFI_EDID_{ProtoName.upper()}_PROTOCOL')

  # Check EFI_EDID_OVERRIDE_PROTOCOL
  if Handle:
    OverrideStr = CheckEdidOverride (Handle)
    if OverrideStr:
      print (f'EDID Override:       {OverrideStr}')

  # Compare Discovered vs Active protocol on the same handle
  if Handle:
    OtherGuid = gEfiEdidActiveProtocolGuid if not IsActiveProtocol else gEfiEdidDiscoveredProtocolGuid
    OtherName = "Active" if not IsActiveProtocol else "Discovered"
    TmpOther  = EfiPy.PVOID ()
    Status = EfiPy.gBS.HandleProtocol (
                         Handle,
                         EfiPy.byref (OtherGuid),
                         EfiPy.byref (TmpOther))
    if not EfiPy.EFI_ERROR (Status):
      OtherProto = EfiPy.cast (TmpOther, EfiPy.POINTER (EFI_EDID_DISCOVERED_PROTOCOL))[0]
      if OtherProto.SizeOfEdid > 0 and OtherProto.Edid:
        OtherBuff = EfiPy.cast (OtherProto.Edid, EfiPy.POINTER (EfiPy.UINT8 * OtherProto.SizeOfEdid)).contents
        if bytes (EdidBuff) == bytes (OtherBuff):
          print (f'EDID Match:          Identical to {OtherName} EDID')
        else:
          print (f'EDID Match:          DIFFERENT from {OtherName} EDID ({OtherProto.SizeOfEdid}B vs {EdidProtocol.SizeOfEdid}B) [Override/Fallback active!]')

  print (f'Manufacture ID:      {DecodePnpId (EdidObj.ManufactureId)}')
  print (f'Product Code:        0x{EdidObj.ProductCode:04X} ({EdidObj.ProductCode})')

  # Extract monitor name, ASCII serial, and native timing
  MonitorName, SerialString, NativeTiming, OtherTimings = ExtractMonitorDescriptors (EdidObj)
  if MonitorName:
    print (f'Monitor Name:        {MonitorName}')

  if SerialString:
    print (f'Serial Number (Str): {SerialString}')
  else:
    print (f'Serial Number (Int): 0x{EdidObj.SerialNumber:08X} ({EdidObj.SerialNumber})')

  # Manufacture Date / Model Year (EDID 1.4 handles 0xFF)
  if EdidObj.ManufactureWeek == 0xFF:
    print (f'Manufacture Date:    {EdidObj.ManufactureYear + 1990} (Model Year)')
  elif EdidObj.ManufactureWeek == 0:
    print (f'Manufacture Date:    {EdidObj.ManufactureYear + 1990}')
  else:
    print (f'Manufacture Date:    {EdidObj.ManufactureYear + 1990}/WW{EdidObj.ManufactureWeek}')

  print (f'EDID version:        {EdidObj.Version}.{EdidObj.Revision}')

  # Screen Size / Aspect Ratio (EDID 1.4 Aspect Ratio handling)
  if EdidObj.Version > 1 or (EdidObj.Version == 1 and EdidObj.Revision >= 4):
    if EdidObj.WidthCM == 0 and EdidObj.HeightCM != 0:
      ArValue = (EdidObj.HeightCM + 99) / 100.0
      print (f'Screen Dimensions:   Aspect Ratio {ArValue:.2f}:1 (Landscape)')
    elif EdidObj.WidthCM != 0 and EdidObj.HeightCM == 0:
      ArValue = (EdidObj.WidthCM + 99) / 100.0
      print (f'Screen Dimensions:   Aspect Ratio 1:{ArValue:.2f} (Portrait)')
    elif EdidObj.WidthCM == 0 and EdidObj.HeightCM == 0:
      print (f'Screen Dimensions:   Undefined / Projector')
    else:
      print (f'Screen Dimensions:   {EdidObj.WidthCM}cm x {EdidObj.HeightCM}cm')
  else:
    if EdidObj.WidthCM or EdidObj.HeightCM:
      print (f'Screen Dimensions:   {EdidObj.WidthCM}cm x {EdidObj.HeightCM}cm')

  # Native Resolution
  if NativeTiming:
    hAct, vAct, sMode, rRate = NativeTiming
    print (f'Native resolution:   {hAct}X{vAct}{sMode}@{rRate}Hz')
  else:
    print (f'Native resolution:   Not defined in DTD')

  if OtherTimings:
    for idx, (hAct, vAct, sMode, rRate, pClk) in enumerate (OtherTimings, 2):
      print (f'Detailed Timing #{idx}:  {hAct}X{vAct}{sMode}@{rRate}Hz ({pClk / 1000000.0:.2f} MHz)')

  # Established Timings
  EstTimings = DecodeEstablishedTimings (EdidObj)
  if EstTimings:
    print (f'Established Timings: {", ".join (EstTimings)}')

  # Standard Timings
  StdTimings = DecodeStandardTimings (EdidObj)
  if StdTimings:
    print (f'Standard Timings:    {", ".join (StdTimings)}')

  TotalBlocks = EdidProtocol.SizeOfEdid // 128
  ClaimedExts = int (EdidObj.Extensions)
  NumExtensions = min (ClaimedExts, TotalBlocks - 1)

  # Video Interface (detected from Byte 14h & CTA-861 VSDB)
  VideoInterfaceStr = DetectVideoInterface (EdidObj, EdidBuff, NumExtensions)
  print (f'Video Interface:     {VideoInterfaceStr}')

  print (f'Extension Blocks:    {EdidObj.Extensions}')
  print (f'Base Checksum:       {ChecksumStatus}')
  if BaseChecksum != 0:
    print (f'  [WARNING] Base EDID Checksum FAILED (Remainder: 0x{BaseChecksum:02X}, expected 0x00)!')

  if ClaimedExts > 0:
    if EdidProtocol.SizeOfEdid < 256:
      print (f'  [WARNING] Header claims {ClaimedExts} extension(s), but buffer size is only {EdidProtocol.SizeOfEdid} Bytes (< 256 Bytes)! Extensions cannot be accessed.')
    elif TotalBlocks - 1 < ClaimedExts:
      print (f'  [WARNING] Truncated EDID buffer: Header claims {ClaimedExts} extension(s), but only {TotalBlocks - 1} block(s) present in buffer!')

  # 3. Verbose StructDump of Base EDID
  if Verbose:
    print (f"\n=== EDID size: {EdidProtocol.SizeOfEdid} Bytes")
    DumpStruct (2, EdidObj, EdidStruct)

  # 4. Extension Blocks Parsing
  # Track total DTD count across entire EDID (CTA-861 NativeFormatNumber counts from Base Block DTD #1)
  GlobalDtdCount = (1 if NativeTiming else 0) + len (OtherTimings)

  for ExtIdx in range (1, NumExtensions + 1):
    BlockOffset = ExtIdx * 128
    if BlockOffset + 128 > EdidProtocol.SizeOfEdid:
      print (f"\n  [ERROR] Extension Block {ExtIdx} offset 0x{BlockOffset:X} exceeds buffer size {EdidProtocol.SizeOfEdid}! Skipping.")
      break
    ExtTag      = EdidBuff[BlockOffset]
    ExtSum      = sum (EdidBuff[BlockOffset : BlockOffset + 128]) & 0xFF
    ExtSumStr   = "OK" if ExtSum == 0 else f"FAIL (0x{ExtSum:02X})"

    # Tag 0x02: CTA-861 (CEA-861)
    if ExtTag == 0x02:
      print (f"\n--- Extension Block {ExtIdx}: CTA-861 (Tag 0x02, Checksum: {ExtSumStr}) ---")
      if ExtSum != 0:
        print (f"  [WARNING] Extension Block {ExtIdx} Checksum FAILED (Remainder: 0x{ExtSum:02X}, expected 0x00)!")
      CtaObj = CtaExtensionHeader.from_address (EfiPy.addressof (EdidBuff) + BlockOffset)
      
      # Summary Info Collection
      CtaVics = []
      CtaAudioInfo = []
      CtaVsdbList = []
      CtaSpeakerList = []

      CtaExtensionFields = copy.copy (CtaExtensionHeader._fields_)
      
      # Determine DBC end boundary (if DtdBeginOffset == 0, DBC spans until checksum byte 127)
      DbcEndOffset = 127 if CtaObj.DtdBeginOffset == 0 else min (int (CtaObj.DtdBeginOffset), 127)
      DbcOffset = 4

      while DbcOffset < DbcEndOffset:
        # Check for zero byte marking padding / early termination
        if EdidBuff[BlockOffset + DbcOffset] == 0:
          break

        DbcHeader = CtaDataBlockHeader.from_address (EfiPy.addressof (EdidBuff) + BlockOffset + DbcOffset)
        DataLen   = DbcHeader.DataBlockByte
        
        if DbcOffset + 1 + DataLen > DbcEndOffset:
          break

        # Tag 2: Video Data Block
        if DbcHeader.BlockTypeTag == 2:
          class DataBlockVideo (EfiPy.LittleEndianStructure):
            _pack_   = 1
            _fields_ = [('Header',             CtaDataBlockHeader),
                        ('VideoDataBlockBody', CtaDataBlockVideo * DataLen)]
          CtaExtensionFields.append ((f'VideoDataBlock_0x{DbcOffset:02X}', DataBlockVideo))
          
          # Collect VICs for summary
          for vIdx in range (DataLen):
            vByte = EdidBuff[BlockOffset + DbcOffset + 1 + vIdx]
            vic = vByte & 0x7F
            isNatVic = (vByte & 0x80) != 0
            CtaVics.append ((vic, isNatVic))

        # Tag 1: Audio Data Block (handles multiple 3-byte SAD descriptors)
        elif DbcHeader.BlockTypeTag == 1:
          SadCount = DataLen // 3
          Rem      = DataLen % 3
          AudioFields = [('Header', CtaDataBlockHeader)]
          if SadCount > 0:
            AudioFields.append (('AudioDescriptors', CtaDataBlockAudioBody * SadCount))
          if Rem > 0:
            AudioFields.append (('ExtraData', EfiPy.UINT8 * Rem))
          class DataBlockAudio (EfiPy.LittleEndianStructure):
            _pack_   = 1
            _fields_ = AudioFields
          CtaExtensionFields.append ((f'AudioDataBlock_0x{DbcOffset:02X}', DataBlockAudio))

          # Collect Audio summary
          FormatMap = {1: "LPCM", 2: "AC-3", 3: "MPEG1", 4: "MP3", 5: "MPEG2", 6: "AAC", 7: "DTS", 8: "ATRAC", 9: "OneBitAudio", 10: "E-AC-3", 11: "DTS-HD", 12: "MAT", 13: "DST", 14: "WMAPro"}
          for aIdx in range (SadCount):
            sOff = BlockOffset + DbcOffset + 1 + aIdx * 3
            b1, b2, b3 = EdidBuff[sOff], EdidBuff[sOff + 1], EdidBuff[sOff + 2]
            fmt = (b1 >> 3) & 0x0F
            ch  = (b1 & 0x07) + 1
            rates = []
            if b2 & 0x01: rates.append ("32k")
            if b2 & 0x02: rates.append ("44.1k")
            if b2 & 0x04: rates.append ("48k")
            if b2 & 0x08: rates.append ("88.2k")
            if b2 & 0x10: rates.append ("96k")
            if b2 & 0x20: rates.append ("176.4k")
            if b2 & 0x40: rates.append ("192k")
            rateStr = "/".join (rates) if rates else "Unknown rate"
            fmtStr = FormatMap.get (fmt, f"Format-{fmt}")
            if fmt == 1:
              depths = []
              if b3 & 0x01: depths.append ("16-bit")
              if b3 & 0x02: depths.append ("20-bit")
              if b3 & 0x04: depths.append ("24-bit")
              depthStr = f", {', '.join (depths)}" if depths else ""
              CtaAudioInfo.append (f"{fmtStr} {ch}ch ({rateStr}{depthStr})")
            else:
              CtaAudioInfo.append (f"{fmtStr} {ch}ch ({rateStr})")

        # Tag 3: Vendor-Specific Data Block (VSDB)
        elif DbcHeader.BlockTypeTag == 3:
          Oui = 0
          if DataLen >= 3:
            Oui0 = EdidBuff[BlockOffset + DbcOffset + 1]
            Oui1 = EdidBuff[BlockOffset + DbcOffset + 2]
            Oui2 = EdidBuff[BlockOffset + DbcOffset + 3]
            Oui  = (Oui2 << 16) | (Oui1 << 8) | Oui0

          if Oui == 0x000C03:
            # HDMI 1.4b VSDB
            VsdbFields = [
              ('Header',          CtaDataBlockHeader),
              ('IeeeOui',         EfiPy.UINT8 * 3),
            ]
            if DataLen >= 5:
              VsdbFields.append (('PhysicalAddress', EfiPy.UINT8 * 2))
            if DataLen >= 6:
              VsdbFields.append (('Features', Hdmi14Features))
            if DataLen >= 7:
              VsdbFields.append (('MaxTmdsClock5MHz', EfiPy.UINT8))
            if DataLen > 7:
              VsdbFields.append (('VendorData', EfiPy.UINT8 * (DataLen - 7)))

            class DataBlockVsdbHdmi14 (EfiPy.LittleEndianStructure):
              _pack_   = 1
              _fields_ = VsdbFields
            CtaExtensionFields.append ((f'VsdbHdmi14_0x{DbcOffset:02X}', DataBlockVsdbHdmi14))

            vsdbSummary = "HDMI 1.4b (OUI: 0x000C03"
            if DataLen >= 5:
              pa0 = EdidBuff[BlockOffset + DbcOffset + 4]
              pa1 = EdidBuff[BlockOffset + DbcOffset + 5]
              vsdbSummary += f", Physical Address: {pa0 >> 4}.{pa0 & 0x0F}.{pa1 >> 4}.{pa1 & 0x0F}"
            if DataLen >= 7:
              maxClock = EdidBuff[BlockOffset + DbcOffset + 7] * 5
              if maxClock > 0:
                vsdbSummary += f", Max TMDS: {maxClock} MHz"
            vsdbSummary += ")"
            CtaVsdbList.append (vsdbSummary)

          elif Oui == 0xC45DD8:
            # HDMI 2.0 / HF-VSDB
            VsdbFields = [
              ('Header',          CtaDataBlockHeader),
              ('IeeeOui',         EfiPy.UINT8 * 3),
              ('Version',         EfiPy.UINT8),
            ]
            if DataLen >= 5:
              VsdbFields.append (('MaxTmdsCharRate5MHz', EfiPy.UINT8))
            if DataLen > 5:
              VsdbFields.append (('HfVendorData', EfiPy.UINT8 * (DataLen - 5)))

            class DataBlockVsdbHdmi20 (EfiPy.LittleEndianStructure):
              _pack_   = 1
              _fields_ = VsdbFields
            CtaExtensionFields.append ((f'VsdbHdmi20_0x{DbcOffset:02X}', DataBlockVsdbHdmi20))

            hfSummary = "HDMI 2.0 HF-VSDB (OUI: 0xC45DD8"
            if DataLen >= 5:
              charRate = EdidBuff[BlockOffset + DbcOffset + 5] * 5
              if charRate > 0:
                hfSummary += f", Max TMDS Character Rate: {charRate} Mcsc"
            hfSummary += ")"
            CtaVsdbList.append (hfSummary)

          else:
            GenericFields = [('Header', CtaDataBlockHeader)]
            if DataLen >= 3:
              GenericFields.append (('IeeeOui', EfiPy.UINT8 * 3))
              if DataLen > 3:
                GenericFields.append (('Data', EfiPy.UINT8 * (DataLen - 3)))
            elif DataLen > 0:
              GenericFields.append (('Data', EfiPy.UINT8 * DataLen))

            class DataBlockVsdbGeneric (EfiPy.LittleEndianStructure):
              _pack_   = 1
              _fields_ = GenericFields
            CtaExtensionFields.append ((f'Vsdb_0x{DbcOffset:02X}', DataBlockVsdbGeneric))
            CtaVsdbList.append (f"VSDB (OUI: 0x{Oui:06X}, Length: {DataLen})")

        # Tag 4: Speaker Allocation Data Block
        elif DbcHeader.BlockTypeTag == 4:
          SpeakerFields = [('Header', CtaDataBlockHeader)]
          if DataLen >= 1:
            SpeakerFields.append (('SpeakerAlloc', SpeakerAllocPayload))
          if DataLen > 1:
            SpeakerFields.append (('Reserved', EfiPy.UINT8 * (DataLen - 1)))
          class DataBlockSpeaker (EfiPy.LittleEndianStructure):
            _pack_   = 1
            _fields_ = SpeakerFields
          CtaExtensionFields.append ((f'SpeakerAlloc_0x{DbcOffset:02X}', DataBlockSpeaker))

          if DataLen >= 1:
            spkByte = EdidBuff[BlockOffset + DbcOffset + 1]
            speakers = []
            if spkByte & 0x01: speakers.append ("FL/FR")
            if spkByte & 0x02: speakers.append ("LFE")
            if spkByte & 0x04: speakers.append ("FC")
            if spkByte & 0x08: speakers.append ("RL/RR")
            if spkByte & 0x10: speakers.append ("RC")
            if spkByte & 0x20: speakers.append ("FLC/FRC")
            if spkByte & 0x40: speakers.append ("RLC/RRC")
            CtaSpeakerList.append (", ".join (speakers) if speakers else "None")

        # Other Tags (Tag 5 VESA DTC, Tag 7 Extended Tag, etc.)
        else:
          class GenericDataBlock (EfiPy.LittleEndianStructure):
            _pack_   = 1
            _fields_ = [('Header', CtaDataBlockHeader),
                        ('Data',   EfiPy.UINT8 * DataLen)]
          CtaExtensionFields.append ((f'Dbc_Tag{DbcHeader.BlockTypeTag}_0x{DbcOffset:02X}', GenericDataBlock))

        DbcOffset += DataLen + 1

      # DBC padding (if DBC finished before DbcEndOffset)
      if DbcOffset < DbcEndOffset:
        CtaExtensionFields.append (('DbcPadding', EfiPy.UINT8 * (DbcEndOffset - DbcOffset)))

      # CTA Detailed Timing Descriptors (DTDs)
      CtaDtdList = []
      if CtaObj.DtdBeginOffset != 0:
        DtdStart = int (CtaObj.DtdBeginOffset)
        DtdCount = 0
        ScanOff  = DtdStart
        while ScanOff + 18 <= 127:
          PClk = EdidBuff[BlockOffset + ScanOff] | (EdidBuff[BlockOffset + ScanOff + 1] << 8)
          if PClk == 0:
            break
          DtdCount += 1
          GlobalDtdCount += 1
          DtdPtr = EfiPy.cast (EfiPy.addressof (EdidBuff) + BlockOffset + ScanOff, EfiPy.POINTER (DetailedTiming))[0]
          Timing = ParseDetailedTiming (DtdPtr)
          if Timing:
            pClk, hA, vA, sM, rR = Timing
            isNat = (GlobalDtdCount <= int (CtaObj.NativeFormatNumber))
            CtaDtdList.append ((pClk, hA, vA, sM, rR, isNat))
          ScanOff += 18

        if DtdCount > 0:
          CtaExtensionFields.append (('DetailedTimings', DetailedTiming * DtdCount))
        
        AfterDtd = DtdStart + DtdCount * 18
        if AfterDtd < 127:
          CtaExtensionFields.append (('Padding', EfiPy.UINT8 * (127 - AfterDtd)))
        CtaExtensionFields.append (('Checksum', EfiPy.UINT8))
      else:
        # DtdBeginOffset == 0: no DTDs
        if DbcEndOffset < 127:
          CtaExtensionFields.append (('Padding', EfiPy.UINT8 * (127 - DbcEndOffset)))
        CtaExtensionFields.append (('Checksum', EfiPy.UINT8))

      # Print Summary for CTA-861 Block
      print (f"  CTA-861 Revision:    {CtaObj.Revision}")
      print (f"  Native DTD Count:    {CtaObj.NativeFormatNumber}")
      FeaturesList = []
      if CtaObj.BasicAudioSupport: FeaturesList.append ("Basic Audio")
      if CtaObj.YCbCr444Support:   FeaturesList.append ("YCbCr 4:4:4")
      if CtaObj.YCbCr422Support:   FeaturesList.append ("YCbCr 4:2:2")
      if CtaObj.UnderScanSupport:  FeaturesList.append ("Underscan")
      if FeaturesList:
        print (f"  Supported Features:  {', '.join (FeaturesList)}")
      
      if CtaVics:
        VicStrs = [f"VIC {vic}{' [Native]' if isNat else ''}" for vic, isNat in CtaVics]
        print (f"  Video Data (VICs):   {', '.join (VicStrs)}")

      if CtaAudioInfo:
        print (f"  Audio Formats:       {'; '.join (CtaAudioInfo)}")

      if CtaSpeakerList:
        print (f"  Speaker Allocations: {'; '.join (CtaSpeakerList)}")

      if CtaVsdbList:
        for vsdb in CtaVsdbList:
          print (f"  Vendor Specific:     {vsdb}")

      if CtaDtdList:
        print (f"  Detailed Timings ({len (CtaDtdList)}):")
        for i, (pClk, hA, vA, sM, rR, isNat) in enumerate (CtaDtdList, 1):
          natStr = " [Native]" if isNat else ""
          print (f"    Timing #{i}: {hA}x{vA}{sM}@{rR}Hz ({pClk / 1000000.0:.2f} MHz){natStr}")
      else:
        print ("  Detailed Timings:    None")

      if Verbose:
        class CtaExtensionStruct (EfiPy.LittleEndianStructure):
          _pack_   = 1
          _fields_ = CtaExtensionFields
        
        CtaExtensionObj = CtaExtensionStruct.from_address (EfiPy.addressof (EdidBuff) + BlockOffset)
        DumpStruct (2, CtaExtensionObj, CtaExtensionStruct)

    elif ExtTag in (0x70, 0x71):
      print (f"\n--- Extension Block {ExtIdx}: DisplayID (Tag 0x{ExtTag:02X}, Checksum: {ExtSumStr}) ---")
      if ExtSum != 0:
        print (f"  [WARNING] Extension Block {ExtIdx} Checksum FAILED (Remainder: 0x{ExtSum:02X}, expected 0x00)!")

      # DisplayID Section parsing (VESA DisplayID Standard v1.3 / v2.0)
      DisRevByte   = EdidBuff[BlockOffset + 1]
      DisMajorVer  = (DisRevByte >> 4) & 0x0F
      DisMinorRev  = DisRevByte & 0x0F
      SectionBytes = EdidBuff[BlockOffset + 2]
      ProdType     = EdidBuff[BlockOffset + 3]
      ProdTypeMap  = {
        0x00: "Extension Section",
        0x01: "Display Panel (Row/Col)",
        0x02: "Display Device (Stand-alone)",
        0x03: "Television Receiver",
        0x04: "Repeater / Switcher",
        0x05: "Direct Drive Monitor"
      }
      prodDesc = ProdTypeMap.get (ProdType, f"Type 0x{ProdType:02X}")
      print (f"  DisplayID Version:   v{DisMajorVer}.{DisMinorRev}")
      print (f"  Section Payload:     {SectionBytes} Bytes")
      print (f"  Product Type:        {prodDesc}")

      # Parse DisplayID Data Blocks
      BlockTagMap = {
        0x00: "Product ID",
        0x01: "Display Parameters",
        0x02: "Color Characteristics",
        0x03: "Type I Timing (Detailed)",
        0x04: "Type II Timing",
        0x05: "Type III Timing",
        0x06: "Type IV Timing",
        0x07: "VESA Timings",
        0x08: "CEA Timings",
        0x09: "Timing Range Limits",
        0x0A: "Product Serial Number",
        0x0B: "ASCII String",
        0x0C: "Display Device Data",
        0x0D: "Interface Power Sequencing",
        0x0E: "Transfer Characteristics",
        0x0F: "Display Interface",
        0x10: "Stereo Display Interface",
        0x12: "Tiled Display Topology",
        0x13: "Adaptive-Sync / Dynamic Video Timing",
        0x20: "Type VII Timing (Detailed)",
        0x21: "Type VIII Timing",
        0x22: "Adaptive-Sync (DisplayID 2.0)",
      }
      disOffset = 4
      disEnd = min (4 + SectionBytes, 127)
      disBlocks  = []
      disTimings = []
      disVrr     = None

      while disOffset + 3 <= disEnd:
        dbTag = EdidBuff[BlockOffset + disOffset]
        dbLen = EdidBuff[BlockOffset + disOffset + 2]
        if disOffset + 3 + dbLen > disEnd:
          break
        tagDesc = BlockTagMap.get (dbTag, f"Tag 0x{dbTag:02X}")
        disBlocks.append (f"{tagDesc} ({dbLen}B)")

        # Decode Type VII Detailed Timing (DisplayID 2.0, Tag 0x20)
        if dbTag == 0x20 and dbLen >= 20:
          numT7 = dbLen // 20
          for t7Idx in range (numT7):
            tOff = BlockOffset + disOffset + 3 + t7Idx * 20
            pClk24 = EdidBuff[tOff] | (EdidBuff[tOff + 1] << 8) | (EdidBuff[tOff + 2] << 16)
            pClkHz = (pClk24 + 1) * 10000
            tFlags = EdidBuff[tOff + 3]
            isPref = (tFlags & 0x80) != 0
            hAct = (EdidBuff[tOff + 4] | (EdidBuff[tOff + 5] << 8)) + 1
            hBlk = (EdidBuff[tOff + 6] | (EdidBuff[tOff + 7] << 8)) + 1
            hTot = hAct + hBlk
            vAct = (EdidBuff[tOff + 12] | (EdidBuff[tOff + 13] << 8)) + 1
            vBlk = (EdidBuff[tOff + 14] | (EdidBuff[tOff + 15] << 8)) + 1
            vTot = vAct + vBlk
            if hTot > 0 and vTot > 0:
              rr = round (pClkHz / (hTot * vTot))
              pClkMhz = pClkHz / 1000000.0
              prefStr = " [Preferred]" if isPref else ""
              disTimings.append (f"{hAct}x{vAct}@{rr}Hz ({pClkMhz:.2f} MHz){prefStr}")

        # Decode Type I Detailed Timing (DisplayID 1.x, Tag 0x03)
        elif dbTag == 0x03 and dbLen >= 20:
          numT1 = dbLen // 20
          for t1Idx in range (numT1):
            tOff = BlockOffset + disOffset + 3 + t1Idx * 20
            pClk24 = EdidBuff[tOff] | (EdidBuff[tOff + 1] << 8) | (EdidBuff[tOff + 2] << 16)
            pClkHz = (pClk24 + 1) * 10000
            tFlags = EdidBuff[tOff + 3]
            isPref = (tFlags & 0x80) != 0
            hAct = (EdidBuff[tOff + 4] | (EdidBuff[tOff + 5] << 8)) + 1
            hBlk = (EdidBuff[tOff + 6] | (EdidBuff[tOff + 7] << 8)) + 1
            hTot = hAct + hBlk
            vAct = (EdidBuff[tOff + 12] | (EdidBuff[tOff + 13] << 8)) + 1
            vBlk = (EdidBuff[tOff + 14] | (EdidBuff[tOff + 15] << 8)) + 1
            vTot = vAct + vBlk
            if hTot > 0 and vTot > 0:
              rr = round (pClkHz / (hTot * vTot))
              pClkMhz = pClkHz / 1000000.0
              prefStr = " [Preferred]" if isPref else ""
              disTimings.append (f"{hAct}x{vAct}@{rr}Hz ({pClkMhz:.2f} MHz){prefStr}")

        # Decode Adaptive-Sync / VRR (DisplayID 2.0 Tag 0x22 or Tag 0x13)
        elif dbTag in (0x13, 0x22) and dbLen >= 4:
          vOff = BlockOffset + disOffset + 3
          minV = EdidBuff[vOff + 1]
          maxV = EdidBuff[vOff + 2]
          if minV > 0 and maxV >= minV:
            disVrr = f"{minV}Hz - {maxV}Hz"

        disOffset += 3 + dbLen

      if disBlocks:
        print (f"  Data Blocks:         {'; '.join (disBlocks)}")
      if disVrr:
        print (f"  Adaptive-Sync (VRR): {disVrr}")
      if disTimings:
        print (f"  Detailed Timings ({len (disTimings)}):")
        for dtIdx, dtStr in enumerate (disTimings, 1):
          print (f"    Timing #{dtIdx}: {dtStr}")

      if Verbose:
        class DisplayIdStruct (EfiPy.LittleEndianStructure):
          _pack_   = 1
          _fields_ = [
            ('Tag',          EfiPy.UINT8),
            ('VersionRev',   EfiPy.UINT8),
            ('SectionBytes', EfiPy.UINT8),
            ('ProductType',  EfiPy.UINT8),
            ('Payload',      EfiPy.UINT8 * min (SectionBytes, 123)),
            ('Padding',      EfiPy.UINT8 * max (0, 123 - SectionBytes)),
            ('Checksum',     EfiPy.UINT8),
          ]
        DisObj = DisplayIdStruct.from_address (EfiPy.addressof (EdidBuff) + BlockOffset)
        DumpStruct (2, DisObj, DisplayIdStruct)

    elif ExtTag == 0xF0:
      print (f"\n--- Extension Block {ExtIdx}: Block Map Extension (Tag 0xF0, Checksum: {ExtSumStr}) ---")
      if ExtSum != 0:
        print (f"  [WARNING] Extension Block {ExtIdx} Checksum FAILED (Remainder: 0x{ExtSum:02X}, expected 0x00)!")

      ExtTagMap = {
        0x02: "CTA-861",
        0x10: "VTB-EXT",
        0x20: "EDID 2.0",
        0x40: "DI-EXT",
        0x50: "LS-EXT",
        0x60: "MI-EXT",
        0x70: "DisplayID 1.x",
        0x71: "DisplayID 2.x",
        0xF0: "Block Map",
      }
      mappedBlocks = []
      for mapIdx in range (1, 127):
        mTag = EdidBuff[BlockOffset + mapIdx]
        if mTag == 0:
          break
        mDesc = ExtTagMap.get (mTag, f"Tag 0x{mTag:02X}")
        mappedBlocks.append (f"Block #{mapIdx}: {mDesc}")
      if mappedBlocks:
        print (f"  Mapped Extensions:   {', '.join (mappedBlocks)}")
      else:
        print ("  Mapped Extensions:   None")

      if Verbose:
        class BlockMapStruct (EfiPy.LittleEndianStructure):
          _pack_   = 1
          _fields_ = [
            ('Tag',       EfiPy.UINT8),
            ('BlockTags', EfiPy.UINT8 * 126),
            ('Checksum',  EfiPy.UINT8),
          ]
        MapObj = BlockMapStruct.from_address (EfiPy.addressof (EdidBuff) + BlockOffset)
        DumpStruct (2, MapObj, BlockMapStruct)

    else:
      print (f"\n--- Extension Block {ExtIdx}: Unknown Extension Tag 0x{ExtTag:02X} (Checksum: {ExtSumStr}) ---")
      if ExtSum != 0:
        print (f"  [WARNING] Extension Block {ExtIdx} Checksum FAILED (Remainder: 0x{ExtSum:02X}, expected 0x00)!")

  # 5. Raw Hex Dump
  if HexDumpMode:
    print ("\n=== Raw EDID Hex Dump ===")
    HexDump (EdidBuff, DumpLead = 1)

def PrintHelp ():
  """Display command line usage and argument options."""
  print ("""
EdidViewer - UEFI Display EDID Analysis Utility (EfiPy2)

Usage:
  python EdidViewer.py [options]

Options:
  -h, --help       Show this help message and exit
  -s, --summary    Summary mode: concise overview without full struct dump (Default)
  -v, --verbose    Verbose mode: full ctypes StructDump & HexDump of all blocks
  -a, --active     Query EFI_EDID_ACTIVE_PROTOCOL (firmware active EDID)
  -d, --discovered Query EFI_EDID_DISCOVERED_PROTOCOL (hardware DDC EDID, default)
  -x, --hex        Print raw Hex Dump for each EDID block
  -b, --bdf <BDF>  Filter display devices by PCI BDF address (e.g. 0000:00:02.0)

Examples:
  python EdidViewer.py                     # Concise summary of all displays
  python EdidViewer.py -v                  # Full verbose decode of all displays
  python EdidViewer.py -a                  # Query Active EDID protocol
  python EdidViewer.py -a -v               # Full verbose decode of Active EDID
  python EdidViewer.py -x                  # Print raw Hex Dump
  python EdidViewer.py -b 0000:00:02.0     # Filter by specific GPU BDF
""")

if __name__ == '__main__':

  Args = sys.argv[1:]
  LowerArgs = [Arg.lower () for Arg in Args]

  if '-h' in LowerArgs or '--help' in LowerArgs or '/?' in LowerArgs:
    PrintHelp ()
    sys.exit (0)

  # CLI options
  # Default is Summary mode to avoid washing out the terminal screen.
  # Use -v / --verbose to enable full ctypes StructDump and HexDump.
  VerboseMode = ('-v' in LowerArgs or '--verbose' in LowerArgs)
  HexDumpMode = ('-x' in LowerArgs or '--hex' in LowerArgs) or VerboseMode
  CheckActive = ('-a' in LowerArgs or '--active' in LowerArgs)

  # PCI BDF filter
  BdfFilter = None
  for i, arg in enumerate (Args):
    if arg.lower () in ('-b', '--bdf') and i + 1 < len (Args):
      BdfFilter = Args[i + 1].strip ()
      break

  TargetGuid = gEfiEdidActiveProtocolGuid if CheckActive else gEfiEdidDiscoveredProtocolGuid
  GuidName   = "EFI_EDID_ACTIVE_PROTOCOL" if CheckActive else "EFI_EDID_DISCOVERED_PROTOCOL"

  Handles = GetEdidHandles (TargetGuid)
  if not Handles and not CheckActive:
    # Fallback to check Active if Discovered has no handles
    Handles = GetEdidHandles (gEfiEdidActiveProtocolGuid)
    if Handles:
      TargetGuid = gEfiEdidActiveProtocolGuid
      GuidName   = "EFI_EDID_ACTIVE_PROTOCOL (Fallback)"

  EdidProtocols = GetEdidProtocols (Handles, TargetGuid)

  # Apply BDF filtering if requested
  if BdfFilter:
    EdidProtocols = [item for item in EdidProtocols if item[3] and BdfFilter.lower () in item[3].lower ()]

  FilterStr = f" matching BDF '{BdfFilter}'" if BdfFilter else ""
  print (f"Searching {GuidName}... Found {len (EdidProtocols)} display device(s){FilterStr}.")

  for EdidItem in EdidProtocols:
    DumpEdid (EdidItem, Verbose = VerboseMode, HexDumpMode = HexDumpMode, IsActiveProtocol = CheckActive)