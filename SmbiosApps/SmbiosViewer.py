#!/usr/bin/python

#
# SmbiosViewer.py
#
# Copyright (C) 2016 - 2026 MaxWu efipy.core@gmail.com All rights reserved.
#
# SmbiosViewer.py is free software: you can redistribute it and/or modify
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

import sys
import EfiPy2 as EfiPy

from EfiPy2.MdePkg.Protocol import Smbios as sb
from EfiPy2.MdePkg.Guid import SmBios as gsb
import EfiPy2.MdePkg.IndustryStandard.SmBios as Isb
from EfiPy2.Lib.HexDump import HexDump
from EfiPy2.Lib.EfiPySmbios import SmbiosBuildStruct
from EfiPy2.Lib.EfiPySmbiosDecode import DecodeSmbiosTypeName, DecodeSmbiosField
from EfiPy2.Lib.gStConfiguration import FindConfiguration

SmbiosDumpDict  = {}

def _FormatDecoded (SmbiosType, RecordKey, KeyValue):
  if SmbiosType is None:
    return ""
  Decoded = DecodeSmbiosField (SmbiosType, RecordKey, KeyValue)
  return f" ({Decoded})" if Decoded else ""

def SmbiosDumpArray (DumpLevel, ArrayValue, FieldName = '', SmbiosStrings = None, SmbiosType = None):

  if   ArrayValue._type_ is EfiPy.UINT8:
    print ("    " * DumpLevel, end = '')
    for Valu in ArrayValue:
      print ('0x%02X ' % Valu, end = '')
    print ('')

  elif ArrayValue._type_ is EfiPy.UINT16:
    print ("    " * DumpLevel, end = '')
    for Valu in ArrayValue:
      print ('0x%04X ' % Valu, end = '')
    print ('')

  elif ArrayValue._type_ is EfiPy.UINT32:
    print ("    " * DumpLevel, end = '')
    for Valu in ArrayValue:
      print ('0x%08X ' % Valu, end = '')
    print ('')

  elif ArrayValue._type_ is EfiPy.UINT64:
    print ("    " * DumpLevel, end = '')
    for Valu in ArrayValue:
      print ('0x%016X ' % Valu, end = '')
    print ('')

  elif ArrayValue._type_ is EfiPy.GUID:
    for Index, Valu in enumerate (ArrayValue):
      print ("    " * DumpLevel + '%d: %s' % (Index, Valu))

  elif issubclass (ArrayValue._type_, EfiPy.Structure):
    for Index, Valu in enumerate (ArrayValue):
      ItemName = f'{FieldName}[{Index}]' if FieldName else f'[{Index}]'
      print ("    " * DumpLevel + "%s: (Struct %s)" % (ItemName, type (Valu).__name__))
      SmbiosDumpStruct (DumpLevel + 1, Valu, SmbiosStrings = SmbiosStrings, SmbiosType = SmbiosType)

  elif issubclass (ArrayValue._type_, EfiPy.Union):
    for Index, Valu in enumerate (ArrayValue):
      ItemName = f'{FieldName}[{Index}]' if FieldName else f'[{Index}]'
      print ("    " * DumpLevel + "%s: (Union %s)" % (ItemName, type (Valu).__name__))
      SmbiosDumpStruct (DumpLevel + 1, Valu, SmbiosStrings = SmbiosStrings, SmbiosType = SmbiosType)

  elif issubclass (ArrayValue._type_, EfiPy.Array):
    for Index, Valu in enumerate (ArrayValue):
      ItemName = f'{FieldName}[{Index}]' if FieldName else f'[{Index}]'
      print ("    " * DumpLevel + "%s: (ARRAY, length: %d)" % (ItemName, len (Valu)))
      SmbiosDumpArray (DumpLevel + 1, Valu, ItemName, SmbiosStrings, SmbiosType)

  else:
    print ("    " * DumpLevel + "%s: (%s)" % (FieldName if FieldName else 'Array', ArrayValue._type_))

def SmbiosDumpTrailing (DumpLevel, SmbiosStruct, ParsedEnd, MaxLength):

  BaseAddr = EfiPy.addressof (SmbiosStruct)
  RemainingLen = MaxLength - ParsedEnd
  RemainingRaw = (EfiPy.UINT8 * RemainingLen).from_address (BaseAddr + ParsedEnd)
  print ("    " * DumpLevel + "TrailingData (offset 0x%X, %d bytes):" % (ParsedEnd, RemainingLen))
  SmbiosDumpArray (DumpLevel + 1, RemainingRaw)

def SmbiosDumpStruct (DumpLevel, SmbiosStruct, MaxLength = None, SmbiosStrings = None, SmbiosType = None):

  ParsedEnd = 0

  for FieldTuple in getattr (SmbiosStruct, '_fields_', []):

    if len (FieldTuple) == 3:
      RecordKey, RecordClass, RecordField = FieldTuple
      FieldDesc = getattr (type (SmbiosStruct), RecordKey)
      FieldByteSize = EfiPy.sizeof (RecordClass)
      if MaxLength is not None and (FieldDesc.offset + FieldByteSize) > MaxLength:
        if isinstance (SmbiosStruct, EfiPy.Structure):
          break
        continue

      if FieldDesc.offset + FieldByteSize > ParsedEnd:
        ParsedEnd = FieldDesc.offset + FieldByteSize

      print ("    " * DumpLevel + "%s (%d): 0x%X" % (RecordKey, RecordField, getattr (SmbiosStruct, RecordKey)))
      continue

    if len (FieldTuple) != 2:
      continue

    RecordKey, RecordClass = FieldTuple

    FieldDesc = getattr (type (SmbiosStruct), RecordKey)
    if MaxLength is not None and (FieldDesc.offset + FieldDesc.size) > MaxLength:
      if isinstance (SmbiosStruct, EfiPy.Structure):
        break
      continue

    if FieldDesc.offset + FieldDesc.size > ParsedEnd:
      ParsedEnd = FieldDesc.offset + FieldDesc.size

    KeyValue = getattr (SmbiosStruct, RecordKey)

    SmbiosDumpFunc = SmbiosDumpDict.get (RecordClass)
    if SmbiosDumpFunc is not None:
      SmbiosDumpFunc (DumpLevel, SmbiosStrings, RecordKey, KeyValue, SmbiosType)

    elif isinstance (KeyValue, EfiPy.Array):
      print ("    " * DumpLevel + "%s: (ARRAY, length: %d)" % (RecordKey, len (KeyValue)))
      SmbiosDumpArray (DumpLevel + 1, KeyValue, RecordKey, SmbiosStrings, SmbiosType)

    elif isinstance (KeyValue, EfiPy.Structure) or isinstance (KeyValue, EfiPy.Union):

      print ("    " * DumpLevel + "%s: (%s)" % (RecordKey, RecordClass))
      ChildType = None if RecordKey == "Hdr" else SmbiosType
      SmbiosDumpStruct (DumpLevel + 1, KeyValue, SmbiosStrings = SmbiosStrings, SmbiosType = ChildType)

    elif isinstance (KeyValue, int):
      print ("    " * DumpLevel + "%s (%s): 0x%X%s" % (RecordKey, RecordClass.__name__, KeyValue, _FormatDecoded (SmbiosType, RecordKey, KeyValue)))

    else:
      print ("    " * DumpLevel + "%s (%s): %s" % (RecordKey, RecordClass.__name__, KeyValue))

  if MaxLength is not None and DumpLevel == 0 and ParsedEnd < MaxLength:
    SmbiosDumpTrailing (DumpLevel, SmbiosStruct, ParsedEnd, MaxLength)

def SmbiosBuildStrings (SmbiosRecord, MaxStrings = 255, MaxBytes = 4096):

  SmbiosStrings = []

  StartAddr = EfiPy.addressof (SmbiosRecord) + SmbiosRecord.Hdr.Length
  CurOffset = 0

  while len (SmbiosStrings) < MaxStrings and CurOffset < MaxBytes:
    FirstByte = EfiPy.UINT8.from_address (StartAddr + CurOffset).value
    if FirstByte == 0:
      break

    StrStart = CurOffset
    while CurOffset < MaxBytes and EfiPy.UINT8.from_address (StartAddr + CurOffset).value != 0:
      CurOffset += 1

    if CurOffset >= MaxBytes:
      break

    SmbiosStrings.append (EfiPy.PCHAR8 (StartAddr + StrStart))
    CurOffset += 1

  return SmbiosStrings

def SmbiosDumpString (DumpLevel, SmbiosStrings, RecordKey, KeyValue, SmbiosType = None):

  print ("    " * DumpLevel +  "%s (SMBIOS_TABLE_STRING, %d): " % (RecordKey, KeyValue.value), end = '')

  if KeyValue.value == 0:
    print ('[Not Specified]')
    return

  if not SmbiosStrings:
    print ('[No Strings]')
    return

  SmbiosString = None
  try:
    SmbiosString = SmbiosStrings [KeyValue.value - 1]
    print ('"%s"' % SmbiosString.value.decode ('utf-8', errors = 'replace'))
  except AttributeError:
    print ('[%s]' % SmbiosString)
  except IndexError:
    print ('[Index Error]')

def SmbiosDumpUint8 (DumpLevel, SmbiosRecord, RecordKey, KeyValue, SmbiosType = None):
  print ("    " * DumpLevel +  "%s (UINT8): 0x%02X%s" % (RecordKey, KeyValue, _FormatDecoded (SmbiosType, RecordKey, KeyValue)))

def SmbiosDumpUint16 (DumpLevel, SmbiosRecord, RecordKey, KeyValue, SmbiosType = None):
  print ("    " * DumpLevel +  "%s (UINT16): 0x%04X%s" % (RecordKey, KeyValue, _FormatDecoded (SmbiosType, RecordKey, KeyValue)))

def SmbiosDumpUint32 (DumpLevel, SmbiosRecord, RecordKey, KeyValue, SmbiosType = None):
  print ("    " * DumpLevel +  "%s (UINT32): 0x%08X%s" % (RecordKey, KeyValue, _FormatDecoded (SmbiosType, RecordKey, KeyValue)))

def SmbiosDumpUint64 (DumpLevel, SmbiosRecord, RecordKey, KeyValue, SmbiosType = None):
  print ("    " * DumpLevel +  "%s (UINT64): 0x%016X%s" % (RecordKey, KeyValue, _FormatDecoded (SmbiosType, RecordKey, KeyValue)))

def SmbiosDumpGuid (DumpLevel, SmbiosRecord, RecordKey, KeyValue, SmbiosType = None):
  print ("    " * DumpLevel +  "%s (GUID): %s" % (RecordKey, KeyValue))

SmbiosDumpDict [Isb.SMBIOS_TABLE_STRING] = SmbiosDumpString
SmbiosDumpDict [EfiPy.UINT8            ] = SmbiosDumpUint8
SmbiosDumpDict [EfiPy.UINT16           ] = SmbiosDumpUint16
SmbiosDumpDict [EfiPy.UINT32           ] = SmbiosDumpUint32
SmbiosDumpDict [EfiPy.UINT64           ] = SmbiosDumpUint64
SmbiosDumpDict [EfiPy.GUID             ] = SmbiosDumpGuid

def SmbiosDumpMain (SmbiosRecord, DumpContent = False, DumpRaw = False, DumpString = False, DecodeSemantic = True):

  #
  #  SMBIOS_STRUCTURE           *SmbiosRecord;
  #  SMBIOS_STRUCTURE_POINTER   SmbiosPointer;
  #
  #  &SmbiosPointer = SmbiosRecord;
  #

  SmbiosTypeX   = SmbiosBuildStruct (SmbiosRecord)
  SmbiosHdr     = SmbiosTypeX.Hdr
  TypeSuffix    = f" ({DecodeSmbiosTypeName (SmbiosHdr.Type)})" if DecodeSemantic else ""
  print (f'''
=======================================
Handle 0x{SmbiosHdr.Handle:04X}, DMI type {SmbiosHdr.Type}{TypeSuffix}, {SmbiosHdr.Length} bytes
=======================================''')
  SmbiosStrings = SmbiosBuildStrings (SmbiosTypeX)

  if DumpContent == True:
    SmbiosDumpStruct (0, SmbiosTypeX, SmbiosHdr.Length, SmbiosStrings, SmbiosHdr.Type if DecodeSemantic else None)

  if DumpRaw == True:
    Raw = (EfiPy.CHAR8 * SmbiosHdr.Length).from_address (EfiPy.addressof (SmbiosHdr))
    print (f'''
RAW:''')
    HexDump (bytes (Raw), OutFile = sys.stdout)

  if DumpString == True:
    print ("\nStrings:\n--------")
    for i, s in enumerate (SmbiosStrings, 1):
      print (' %d): "%s"' % (i, s.value.decode ('utf-8', errors = 'replace')))

def SmbiosMatchFilter (SmbiosHdr, TypeFilter = None, HandleFilter = None):

  if TypeFilter is not None and SmbiosHdr.Type not in TypeFilter:
    return False
  if HandleFilter is not None and SmbiosHdr.Handle not in HandleFilter:
    return False
  return True

def SmbiosDumpFromConfigTable (DumpContent = True, DumpRaw = True, DumpString = True, TypeFilter = None, HandleFilter = None, DecodeSemantic = True):

  TableStart = 0
  TableEnd   = 0
  MaxRecords = 0

  EntryPoint = FindConfiguration (gsb.gEfiSmbios3TableGuid, Isb.SMBIOS_TABLE_3_0_ENTRY_POINT)
  if EntryPoint is not None and bytes (EntryPoint.AnchorString) == Isb.SMBIOS_3_0_ANCHOR_STRING:
    print ('''SMBIOS (ConfigurationTable 3.0)
    MajorVersion: %d
    MinorVersion: %d''' % (EntryPoint.MajorVersion, EntryPoint.MinorVersion))
    TableStart = EntryPoint.TableAddress
    TableEnd   = TableStart + EntryPoint.TableMaximumSize

  if TableStart == 0:
    EntryPoint = FindConfiguration (gsb.gEfiSmbiosTableGuid, Isb.SMBIOS_TABLE_ENTRY_POINT)
    if EntryPoint is not None and bytes (EntryPoint.AnchorString) == Isb.SMBIOS_ANCHOR_STRING:
      print ('''SMBIOS (ConfigurationTable 2.x)
    MajorVersion: %d
    MinorVersion: %d''' % (EntryPoint.MajorVersion, EntryPoint.MinorVersion))
      TableStart = EntryPoint.TableAddress
      TableEnd   = TableStart + EntryPoint.TableLength
      MaxRecords = EntryPoint.NumberOfSmbiosStructures

  if TableStart == 0 or TableEnd <= TableStart:
    return False

  CurAddr      = TableStart
  RecordCount  = 0
  MatchedCount = 0
  HdrSize      = EfiPy.sizeof (Isb.SMBIOS_STRUCTURE)

  while CurAddr + HdrSize <= TableEnd:
    if MaxRecords > 0 and RecordCount >= MaxRecords:
      break

    SmbiosHdr = Isb.SMBIOS_STRUCTURE.from_address (CurAddr)
    if SmbiosHdr.Length < HdrSize or (CurAddr + SmbiosHdr.Length) > TableEnd:
      break

    if SmbiosMatchFilter (SmbiosHdr, TypeFilter, HandleFilter):
      SmbiosRecord = EfiPy.cast (CurAddr, EfiPy.POINTER (sb.EFI_SMBIOS_TABLE_HEADER))
      SmbiosDumpMain (SmbiosRecord, DumpContent, DumpRaw, DumpString, DecodeSemantic)
      MatchedCount += 1
    RecordCount += 1

    if SmbiosHdr.Type == Isb.SMBIOS_TYPE_END_OF_TABLE:
      break

    NextAddr = CurAddr + SmbiosHdr.Length
    while NextAddr + 1 < TableEnd:
      if (EfiPy.UINT8.from_address (NextAddr).value == 0 and
          EfiPy.UINT8.from_address (NextAddr + 1).value == 0):
        NextAddr += 2
        break
      NextAddr += 1
    else:
      break

    CurAddr = NextAddr

  if (TypeFilter is not None or HandleFilter is not None) and MatchedCount == 0:
    print ("\nNo matching SMBIOS records found.")

  return True

def PrintHelp ():
  print ("""
SmbiosViewer - UEFI SMBIOS Table Dump Utility (EfiPy2)

Usage:
  python SmbiosViewer.py [options]

Options:
  -h, --help                Show this help message and exit
  -t, --type <T1[,T2,...]>  Filter by SMBIOS Type(s) (decimal or 0x hex; repeatable)
  -H, --handle <H1[,H2,..]> Filter by SMBIOS Handle(s) (decimal or 0x hex; repeatable)
  -l, --list                List headers only (same as --no-content --no-raw --no-strings)
  --no-content              Omit structured field dump
  --no-raw                  Omit RAW hex dump
  --no-strings              Omit Strings section dump
  --no-decode               Disable SMBIOS enum and unit semantic decoding
  --config-table            Read SMBIOS from Configuration Table instead of Protocol
  -o, --output <FILE>       Write output to FILE instead of stdout

Examples:
  python SmbiosViewer.py                       # Dump all records (content + RAW + strings)
  python SmbiosViewer.py -t 0,1,17 --no-raw    # Dump Type 0, 1, 17 without RAW hex
  python SmbiosViewer.py -H 0x0014             # Dump only Handle 0x0014
  python SmbiosViewer.py -l                    # List all SMBIOS handles and types
  python SmbiosViewer.py -o SmbiosDump.txt     # Save output to SmbiosDump.txt
""")

def ParseIntSet (Text, OptName):
  Result = set ()
  for Token in Text.split (","):
    Token = Token.strip ()
    if not Token:
      continue
    try:
      Result.add (int (Token, 0))
    except ValueError:
      raise ValueError (f"Invalid integer value '{Token}' for {OptName}")
  if not Result:
    raise ValueError (f"Missing value for {OptName}")
  return Result

def ParseArgs (Argv):
  Opts = {
    "Help"          : False,
    "TypeFilter"    : None,
    "HandleFilter"  : None,
    "DumpContent"   : True,
    "DumpRaw"       : True,
    "DumpString"    : True,
    "DecodeSemantic": True,
    "UseConfigTable": False,
    "OutputFile"    : None,
  }

  Idx = 0
  while Idx < len (Argv):
    Arg = Argv[Idx]

    if Arg in ("-h", "--help", "/?"):
      Opts["Help"] = True
      return Opts

    elif Arg in ("-t", "--type"):
      if Idx + 1 >= len (Argv):
        raise ValueError (f"Option {Arg} requires a value")
      Idx += 1
      Types = ParseIntSet (Argv[Idx], Arg)
      if Opts["TypeFilter"] is None:
        Opts["TypeFilter"] = Types
      else:
        Opts["TypeFilter"].update (Types)

    elif Arg in ("-H", "--handle"):
      if Idx + 1 >= len (Argv):
        raise ValueError (f"Option {Arg} requires a value")
      Idx += 1
      Handles = ParseIntSet (Argv[Idx], Arg)
      if Opts["HandleFilter"] is None:
        Opts["HandleFilter"] = Handles
      else:
        Opts["HandleFilter"].update (Handles)

    elif Arg in ("-l", "--list"):
      Opts["DumpContent"] = False
      Opts["DumpRaw"]     = False
      Opts["DumpString"]  = False

    elif Arg == "--no-content":
      Opts["DumpContent"] = False

    elif Arg == "--no-raw":
      Opts["DumpRaw"] = False

    elif Arg == "--no-strings":
      Opts["DumpString"] = False

    elif Arg == "--no-decode":
      Opts["DecodeSemantic"] = False

    elif Arg == "--config-table":
      Opts["UseConfigTable"] = True

    elif Arg in ("-o", "--output"):
      if Idx + 1 >= len (Argv):
        raise ValueError (f"Option {Arg} requires a file path")
      Idx += 1
      Opts["OutputFile"] = Argv[Idx]

    else:
      raise ValueError (f"Unknown option: {Arg}")

    Idx += 1

  return Opts

def RunViewer (Opts):

  DumpContent    = Opts["DumpContent"]
  DumpRaw        = Opts["DumpRaw"]
  DumpString     = Opts["DumpString"]
  DecodeSemantic = Opts["DecodeSemantic"]
  TypeFilter     = Opts["TypeFilter"]
  HandleFilter   = Opts["HandleFilter"]

  if Opts["UseConfigTable"]:
    if not SmbiosDumpFromConfigTable (DumpContent, DumpRaw, DumpString, TypeFilter, HandleFilter, DecodeSemantic):
      print ("SMBIOS ConfigurationTable not found.")
      return 1
    return 0

  Interface = EfiPy.PVOID ()

  Status = EfiPy.gBS.LocateProtocol (
                  EfiPy.byref (sb.gEfiSmbiosProtocolGuid),
                  None,
                  EfiPy.byref (Interface)
                  )
  if EfiPy.EFI_ERROR (Status):
    print ("LocateProtocol Error: 0x%X, fallback to ConfigurationTable..." % Status)
    if not SmbiosDumpFromConfigTable (DumpContent, DumpRaw, DumpString, TypeFilter, HandleFilter, DecodeSemantic):
      print ("SMBIOS ConfigurationTable not found.")
      return 1
    return 0

  SmbiosProtocol = EfiPy.cast (Interface, EfiPy.POINTER(sb.EFI_SMBIOS_PROTOCOL))

  print ('''SMBIOS
    MajorVersion: %d
    MinorVersion: %d'''% (SmbiosProtocol[0].MajorVersion, SmbiosProtocol[0].MinorVersion))

  SmbiosHandle = sb.EFI_SMBIOS_HANDLE (Isb.SMBIOS_HANDLE_PI_RESERVED)
  SmbiosRecord = EfiPy.POINTER(sb.EFI_SMBIOS_TABLE_HEADER)()
  MatchedCount = 0

  while (1):
    Status = SmbiosProtocol[0].GetNext (
               SmbiosProtocol,
               EfiPy.byref (SmbiosHandle),
               None,
               EfiPy.byref (SmbiosRecord),
               None)
    if Status == EfiPy.EFI_NOT_FOUND:
      break
    if EfiPy.EFI_ERROR (Status):
      print ("GetNext Error: 0x%X" % Status)
      return 1

    if SmbiosMatchFilter (SmbiosRecord[0], TypeFilter, HandleFilter):
      SmbiosDumpMain (SmbiosRecord, DumpContent, DumpRaw, DumpString, DecodeSemantic)
      MatchedCount += 1

  if (TypeFilter is not None or HandleFilter is not None) and MatchedCount == 0:
    print ("\nNo matching SMBIOS records found.")

  return 0

if __name__ == "__main__":

  try:
    Opts = ParseArgs (sys.argv[1:])
  except ValueError as Err:
    print (f"Argument Error: {Err}")
    print ("Use -h or --help for usage.")
    sys.exit (1)

  if Opts["Help"]:
    PrintHelp ()
    sys.exit (0)

  ExitCode = 0
  if Opts["OutputFile"]:
    OrigStdout = sys.stdout
    try:
      with open (Opts["OutputFile"], "w", encoding = "utf-8") as OutFp:
        sys.stdout = OutFp
        ExitCode = RunViewer (Opts)
    except OSError as Err:
      sys.stdout = OrigStdout
      print (f"Cannot open output file '{Opts['OutputFile']}': {Err}")
      sys.exit (1)
    finally:
      sys.stdout = OrigStdout

    if ExitCode == 0:
      print (f"Output saved to: {Opts['OutputFile']}")
  else:
    ExitCode = RunViewer (Opts)

  sys.exit (ExitCode)