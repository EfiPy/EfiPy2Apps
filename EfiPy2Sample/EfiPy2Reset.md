# EfiPy2Reset.py 說明文件

| 文件項目 | 說明 |
|---|---|
| 目標程式 | `EfiPy2Reset.py` |
| 核心相依模組 | `EfiPy2.Lib.Reset`、`EfiPy2.MdePkg.Uefi.UefiMultiPhase` |
| 執行環境 | UEFI Shell + EfiPy2 |
| 存取模式 | System Control（會觸發系統重開機或關機） |
| 關聯介面 | UEFI `gRT.ResetSystem`、ACPI FADT (`FACP`) `ResetReg`、x86 I/O Port `0xCF9` |

---

## 1. 概述

`EfiPy2Reset.py` 是 EfiPy2 的系統重開機／關機示範工具，透過呼叫 `EfiPy2.Lib.Reset.Reset` 提供的靜態方法，讓使用者在 UEFI Shell 下測試現代 x86 UEFI 平台常用的系統重置（Reset）與關機（Shutdown）機制，包含：

1. **x86 PCI Reset Control Register（I/O Port `0xCF9`）**：Warm / Cold Reset
2. **UEFI Runtime Service（`gRT.ResetSystem`）**：Warm / Cold / Shutdown / Platform-Specific Reset
3. **ACPI Reset**：讀取 ACPI `FACP`（FADT）的 `ResetReg` 與 `ResetValue` 執行重置

---

## 2. 命令列參數說明

```shell
python EfiPy2Reset.py [-h] [-w] [-c] [-a] [-u] [-d] [-n]
```

| 參數 | 長參數 | 說明 | 對應呼叫 |
|---|---|---|---|
| `-w` | `--warm` | 預設透過 I/O Port `0xCF9` 寫入 `0x06` 執行 Warm Reset；搭配 `-u` 改走 UEFI `EfiResetWarm` | `Reset.Cf9Reset(0x06, DryRun)` 或 `Reset.UefiOp(EfiResetWarm, DryRun)` |
| `-c` | `--cold` | 預設透過 I/O Port `0xCF9` 寫入 `0x0E` 執行 Cold Reset；搭配 `-u` 改走 UEFI `EfiResetCold` | `Reset.Cf9Reset(0x0E, DryRun)` 或 `Reset.UefiOp(EfiResetCold, DryRun)` |
| `-a` | `--acpi` | 解析 ACPI `FACP`（FADT）表格的 `ResetReg` 與 `ResetValue` 執行重置 | `Reset.AcpiReset(DryRun)` |
| `-u` | `--uefi` | 指定使用 UEFI `gRT.ResetSystem`；可搭配 `-w` / `-c`，單獨使用時執行 `EfiResetPlatformSpecific` | `Reset.UefiOp(..., DryRun)` |
| `-d` | `--shutdown` | 透過 UEFI `gRT.ResetSystem` 執行關機（`EfiResetShutdown`） | `Reset.UefiOp(EfiResetShutdown, DryRun)` |
| `-n` | `--dry-run` | 僅印出即將執行的 Reset/Shutdown 動作，不實際送出硬體指令 | 傳入 `DryRun=True` |
| `-h` | `--help` | 顯示參數說明並結束 | — |

### 參數組合與優先順序規則

- `-w`、`-c`、`-a`、`-d` 彼此互斥；若同時指定超過一個，程式會印出提示訊息並結束，不執行重置。
- `-u`（`--uefi`）可與 `-w` 或 `-c` 搭配使用，將 Warm / Cold Reset 切換為呼叫 UEFI Runtime Service `gRT.ResetSystem()`。
- `-n`（`--dry-run`）可與任意模式搭配使用，用於確認將觸發的 Reset 路徑與暫存器位址而不實際重開機／關機。
- **不帶任何參數直接執行時**，依設計預設走 `else` 分支呼叫 `Reset.UefiOp(EfiResetShutdown)` 進行關機。

---

## 3. Reset 機制與底層實作對應

| 機制 | 底層動作（`EfiPy2.Lib.Reset`） | 適用說明 |
|---|---|---|
| CF9 Reset (`0x06` / `0x0E`) | 透過 `X86Processor.Me.Iow8(0xCF9, Value)` 寫入晶片組 Reset Control Register | x86 / PCH 平台常用；`0x06` Warm、`0x0E` Full/Cold |
| UEFI `gRT.ResetSystem` | 呼叫 `gRT.ResetSystem(ResetType, EFI_SUCCESS, 0, None)` | 最標準、跨平台的 UEFI 重開機／關機方式 |
| ACPI Reset | 透過 `ExtractTable(b'FACP', 0)` 與 `AcpiFacpParser` 取得 `ResetReg` 與 `ResetValue`，依 `AddressSpaceId`（System Memory / System I/O / PCI Config Space）寫入 | 依賴平台 FADT 正確宣告 Reset Register |

---

## 4. UEFI Shell 執行範例

切換至範例目錄後執行：

```shell
# 查看參數說明
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py --help

# 使用 CF9 執行 Cold Reset
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py -c

# 使用 UEFI Runtime Service 執行 Warm Reset
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py -w -u

# 使用 UEFI Runtime Service 執行 Cold Reset
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py -c -u

# 使用 ACPI FADT Reset Register 執行重開機
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py -a

# 使用 UEFI Runtime Service 關機（不帶任何參數亦為關機）
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py -d

# Dry-run 測試（僅印出動作，不實際重開機或關機）
FS0:\Efi\Apps\EfiPy2Sample> python EfiPy2Reset.py -c -n
```

---

## 5. 注意事項

> [!WARNING]
> 本程式會直接觸發硬體重開機或關機，執行前請確認已保存必要資料或 log；不帶任何參數直接執行時預設會關機（可加上 `-n` / `--dry-run` 先行測試）。

1. **硬體相容性差異**：CF9 與 ACPI Reset 均與晶片組／虛擬機（如 QEMU）實作相關，若需穩定跨平台重置，建議優先搭配 `-u` 使用 UEFI `gRT.ResetSystem`。
