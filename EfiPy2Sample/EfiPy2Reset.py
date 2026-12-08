# EfiPy2Reset.py
#
#   part of EfiPy2
#
# Copyright (C) 2025 MaxWu efipy.core@gmail.com
#   GPL-2.0
#

from EfiPy2.Lib.Reset import Reset

def main ():
    import argparse

    parser = argparse.ArgumentParser (prog = 'EfiPy2Reset.py')

    parser.add_argument ('-w', '--warm', action = 'store_true', help = 'warm reset via CF9 set as 0x06.')
    parser.add_argument ('-c', '--cold', action = 'store_true', help = 'cold reset via CF9 set as 0x0E.')
    parser.add_argument ('-a', '--acpi', action = 'store_true', help = 'system reset via ACPI.')
    parser.add_argument ('-u', '--uefi', action = 'store_true', help = 'UEFI gRT.ResetSystem operation')
    parser.add_argument ('-d', '--shutdown', action = 'store_true', help = 'Shutdown via gRT.ResetSystem')
    parser.add_argument ('-n', '--dry-run', action = 'store_true', help = 'dry run without executing actual reset/shutdown')
    args = parser.parse_args ()

    if sum ((args.warm, args.cold, args.acpi, args.shutdown)) > 1:
        print ('Only one or none argument are allowed in this program')
        return

    if args.warm:
        if args.uefi:
            from EfiPy2.MdePkg.Uefi.UefiMultiPhase import EfiResetWarm
            Reset.UefiOp (EfiResetWarm, args.dry_run)
        else:
            Reset.Cf9Reset (0x06, args.dry_run)
    elif args.cold:
        if args.uefi:
            from EfiPy2.MdePkg.Uefi.UefiMultiPhase import EfiResetCold
            Reset.UefiOp (EfiResetCold, args.dry_run)
        else:
            Reset.Cf9Reset (0x0E, args.dry_run)
    elif args.acpi:
        Reset.AcpiReset (args.dry_run)
    elif args.shutdown:
        from EfiPy2.MdePkg.Uefi.UefiMultiPhase import EfiResetShutdown
        Reset.UefiOp (EfiResetShutdown, args.dry_run)
    elif args.uefi:
        from EfiPy2.MdePkg.Uefi.UefiMultiPhase import EfiResetPlatformSpecific
        Reset.UefiOp (EfiResetPlatformSpecific, args.dry_run)
    else:
        from EfiPy2.MdePkg.Uefi.UefiMultiPhase import EfiResetShutdown
        Reset.UefiOp (EfiResetShutdown, args.dry_run)

if __name__ == '__main__':
    main ()