#!/usr/bin/python

#
# StConfigurationSample.py
#
#   Sample script demonstrating EfiPy2.Lib.gStConfiguration usage
#   part of EfiPy2
#
# Copyright (C) 2026 MaxWu efipy.core@gmail.com All rights reserved.
#
# StConfigurationSample.py is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 2 of the License.
#
# EfiPy2 is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with EfiPy2.  If not, see <http://www.gnu.org/licenses/>.
#

import EfiPy2 as EfiPy

from EfiPy2.Lib.gStConfiguration import RetrieveConfiguration, FindConfiguration

from EfiPy2.MdePkg.Guid.Acpi import gEfiAcpi10TableGuid, gEfiAcpi20TableGuid
from EfiPy2.MdePkg.Guid.SmBios import gEfiSmbiosTableGuid, gEfiSmbios3TableGuid
from EfiPy2.MdePkg.Guid.Mps import gEfiMpsTableGuid
from EfiPy2.MdePkg.Guid.DxeServices import gEfiDxeServicesTableGuid
from EfiPy2.MdePkg.Guid.HobList import gEfiHobListGuid
from EfiPy2.MdePkg.Guid.DebugImageInfoTable import (
  gEfiDebugImageInfoTableGuid,
  EFI_DEBUG_IMAGE_INFO_TABLE_HEADER,
)
from EfiPy2.MdePkg.Guid.MemoryAttributesTable import gEfiMemoryAttributesTableGuid
from EfiPy2.MdePkg.Guid.RtPropertiesTable import (
  gEfiRtPropertiesTableGuid,
  EFI_RT_PROPERTIES_TABLE,
)
from EfiPy2.MdePkg.Guid.SystemResourceTable import (
  gEfiSystemResourceTableGuid,
  EFI_SYSTEM_RESOURCE_TABLE,
)

from EfiPy2.MdePkg.IndustryStandard.Acpi20 import (
  EFI_ACPI_2_0_ROOT_SYSTEM_DESCRIPTION_POINTER,
)
from EfiPy2.MdePkg.IndustryStandard.SmBios import (
  SMBIOS_TABLE_ENTRY_POINT,
  SMBIOS_TABLE_3_0_ENTRY_POINT,
  SMBIOS_ANCHOR_STRING,
  SMBIOS_3_0_ANCHOR_STRING,
)

KNOWN_CONFIG_TABLES = [
  (gEfiAcpi20TableGuid,           "ACPI 2.0+ Table (RSDP)"),
  (gEfiAcpi10TableGuid,           "ACPI 1.0 Table (RSDP)"),
  (gEfiSmbios3TableGuid,          "SMBIOS 3.0+ Table"),
  (gEfiSmbiosTableGuid,           "SMBIOS 2.x Table"),
  (gEfiMpsTableGuid,              "MPS Table"),
  (gEfiDxeServicesTableGuid,      "DXE Services Table"),
  (gEfiHobListGuid,               "HOB List"),
  (gEfiDebugImageInfoTableGuid,   "Debug Image Info Table"),
  (gEfiMemoryAttributesTableGuid, "Memory Attributes Table"),
  (gEfiRtPropertiesTableGuid,     "RT Properties Table"),
  (gEfiSystemResourceTableGuid,   "System Resource Table (ESRT)"),
]

def LookupGuidName (TargetGuid):

  for KnownGuid, Name in KNOWN_CONFIG_TABLES:
    if TargetGuid == KnownGuid:
      return Name
  return "Unknown / Vendor-Specific"

def DemoRetrieveConfiguration ():

  print ("======================================================================")
  print ("[Demo 1] RetrieveConfiguration() - Enumerate All Configuration Tables")
  print ("======================================================================")

  Cfgs = RetrieveConfiguration ()
  print (f"Total Configuration Table Entries: {len (Cfgs)}\n")
  print (f"{'Idx':>3}  {'VendorGuid':<38}  {'VendorTable':<18}  Description")
  print ("-" * 92)

  for Index, (VendorGuid, VendorTable) in enumerate (Cfgs):
    Name = LookupGuidName (VendorGuid)
    print (f"{Index:3d}  {str (VendorGuid):<38}  0x{VendorTable:016X}  {Name}")

  print ("")

def DemoFindConfigurationAddress ():

  print ("======================================================================")
  print ("[Demo 2] FindConfiguration(Guid) - Retrieve Raw Table Address")
  print ("======================================================================")

  TargetGuids = [
    ("gEfiAcpi20TableGuid",   gEfiAcpi20TableGuid),
    ("gEfiSmbios3TableGuid",  gEfiSmbios3TableGuid),
    ("gEfiHobListGuid",       gEfiHobListGuid),
    ("NonExistentSampleGuid", EfiPy.EFI_GUID (0x12345678, 0x9ABC, 0xDEF0, (0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88))),
  ]

  for Label, Guid in TargetGuids:
    TableAddr = FindConfiguration (Guid)
    if TableAddr is None:
      print (f"  {Label:<24}: Not Found (None)")
    else:
      print (f"  {Label:<24}: 0x{TableAddr:016X}")

  print ("")

def DemoFindConfigurationStruct ():

  print ("======================================================================")
  print ("[Demo 3] FindConfiguration(Guid, CfgType) - Map to EfiPy2 Structure")
  print ("======================================================================")

  #
  # 3.1 ACPI 2.0+ RSDP
  #
  print ("--- 3.1 ACPI 2.0+ RSDP ---")
  Rsdp = FindConfiguration (gEfiAcpi20TableGuid, EFI_ACPI_2_0_ROOT_SYSTEM_DESCRIPTION_POINTER)
  if Rsdp is not None:
    SigBytes = Rsdp.Signature.to_bytes (8, "little")
    OemId    = bytes (Rsdp.OemId[:]).decode ("ascii", errors = "replace")
    print (f"  Address     : 0x{EfiPy.addressof (Rsdp):016X}")
    print (f"  Signature   : {SigBytes}")
    print (f"  Revision    : {Rsdp.Revision}")
    print (f"  OemId       : {OemId}")
    print (f"  RsdtAddress : 0x{Rsdp.RsdtAddress:08X}")
    print (f"  XsdtAddress : 0x{Rsdp.XsdtAddress:016X}")
  else:
    print ("  ACPI 2.0+ Table not found.")

  #
  # 3.2 SMBIOS Entry Point (3.0+ first, fallback to 2.x)
  #
  print ("\n--- 3.2 SMBIOS Entry Point ---")
  Smbios3 = FindConfiguration (gEfiSmbios3TableGuid, SMBIOS_TABLE_3_0_ENTRY_POINT)
  if Smbios3 is not None and bytes (Smbios3.AnchorString) == SMBIOS_3_0_ANCHOR_STRING:
    print (f"  Version          : SMBIOS {Smbios3.MajorVersion}.{Smbios3.MinorVersion} (3.0 Entry Point)")
    print (f"  AnchorString     : {bytes (Smbios3.AnchorString)}")
    print (f"  TableAddress     : 0x{Smbios3.TableAddress:016X}")
    print (f"  TableMaximumSize : {Smbios3.TableMaximumSize} bytes")
  else:
    Smbios2 = FindConfiguration (gEfiSmbiosTableGuid, SMBIOS_TABLE_ENTRY_POINT)
    if Smbios2 is not None and bytes (Smbios2.AnchorString) == SMBIOS_ANCHOR_STRING:
      print (f"  Version          : SMBIOS {Smbios2.MajorVersion}.{Smbios2.MinorVersion} (2.x Entry Point)")
      print (f"  AnchorString     : {bytes (Smbios2.AnchorString)}")
      print (f"  TableAddress     : 0x{Smbios2.TableAddress:08X}")
      print (f"  TableLength      : {Smbios2.TableLength} bytes")
      print (f"  NumStructures    : {Smbios2.NumberOfSmbiosStructures}")
    else:
      print ("  SMBIOS Table not found.")

  #
  # 3.3 Runtime Services Properties Table (UEFI 2.8+)
  #
  print ("\n--- 3.3 RT Properties Table ---")
  RtProps = FindConfiguration (gEfiRtPropertiesTableGuid, EFI_RT_PROPERTIES_TABLE)
  if RtProps is not None:
    print (f"  Version                  : 0x{RtProps.Version:04X}")
    print (f"  Length                   : {RtProps.Length} bytes")
    print (f"  RuntimeServicesSupported : 0x{RtProps.RuntimeServicesSupported:08X}")
  else:
    print ("  RT Properties Table not found.")

  #
  # 3.4 Debug Image Info Table Header
  #
  print ("\n--- 3.4 Debug Image Info Table Header ---")
  DbgImg = FindConfiguration (gEfiDebugImageInfoTableGuid, EFI_DEBUG_IMAGE_INFO_TABLE_HEADER)
  if DbgImg is not None:
    print (f"  UpdateStatus : 0x{DbgImg.UpdateStatus:08X}")
    print (f"  TableSize    : {DbgImg.TableSize}")
  else:
    print ("  Debug Image Info Table not found.")

  #
  # 3.5 EFI System Resource Table (ESRT)
  #
  print ("\n--- 3.5 System Resource Table (ESRT) ---")
  Esrt = FindConfiguration (gEfiSystemResourceTableGuid, EFI_SYSTEM_RESOURCE_TABLE)
  if Esrt is not None:
    print (f"  FwResourceCount    : {Esrt.FwResourceCount}")
    print (f"  FwResourceCountMax : {Esrt.FwResourceCountMax}")
    print (f"  FwResourceVersion  : {Esrt.FwResourceVersion}")
  else:
    print ("  ESRT not found.")

  print ("")

def DemoInvalidGuidHandling ():

  print ("======================================================================")
  print ("[Demo 4] FindConfiguration() - Parameter Type Validation (TypeError)")
  print ("======================================================================")

  for BadGuid in (None, "8868E871-E4F1-11D3-BC22-0080C73C8881"):
    try:
      FindConfiguration (BadGuid)
    except TypeError as Err:
      print (f"  FindConfiguration({BadGuid!r}) raised TypeError -> {Err}")

  print ("")

if __name__ == "__main__":

  DemoRetrieveConfiguration ()
  DemoFindConfigurationAddress ()
  DemoFindConfigurationStruct ()
  DemoInvalidGuidHandling ()
