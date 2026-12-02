# StConfigurationSample.py 說明文件

| 文件項目 | 說明 |
|---|---|
| 目標程式 | `StConfigurationSample.py` |
| 核心相依模組 | `EfiPy2.Lib.gStConfiguration` |
| 執行環境 | UEFI Shell + EfiPy2 |
| 存取模式 | Read-Only（唯讀） |
| 關聯 UEFI 結構 | `EFI_SYSTEM_TABLE.ConfigurationTable`、`EFI_CONFIGURATION_TABLE` |

---

## 1. 概述與背景

在 UEFI 系統中，`EFI_SYSTEM_TABLE`（於 EfiPy2 中對應為 `EfiPy.gST`）包含兩個與系統組態表相關的欄位：

- `NumberOfTableEntries`：目前系統中已註冊的 Configuration Table 總數。
- `ConfigurationTable`：指向 `EFI_CONFIGURATION_TABLE` 陣列的指標，每個項目由一組 `(VendorGuid, VendorTable)` 構成：
  - `VendorGuid`（`EFI_GUID`）：用來識別該表格種類的唯一識別碼（例如 ACPI 2.0 RSDP、SMBIOS 3.0、HOB List、ESRT 等）。
  - `VendorTable`（`VOID *` / 記憶體位址）：指向該表格實際資料結構的實體／線性位址。

`EfiPy2.Lib.gStConfiguration` 將上述底層存取流程封裝為簡潔的 Python 函式，讓使用者不需手動走訪 `EfiPy.gST.ConfigurationTable` 陣列或自行呼叫 `from_address()`，即可列舉或查找特定的系統組態表。

`StConfigurationSample.py` 即為示範如何完整運用 `EfiPy2.Lib.gStConfiguration` 的範例程式。

---

## 2. `EfiPy2.Lib.gStConfiguration` API 說明

`EfiPy2.Lib.gStConfiguration` 共提供兩個公開函式：

### 2.1 `RetrieveConfiguration()`

```python
from EfiPy2.Lib.gStConfiguration import RetrieveConfiguration

Cfgs = RetrieveConfiguration()
```

- **功能**：走訪 `EfiPy.gST.NumberOfTableEntries`，取出 `EfiPy.gST.ConfigurationTable` 中的每一筆項目。
- **回傳值**：`list[tuple[EFI_GUID, int]]`
  - 清單中的每個元素皆為 `(VendorGuid, VendorTable)` 二元組。
  - `VendorGuid` 為 `EfiPy.EFI_GUID` 物件；`VendorTable` 為該表格的位址（整數）。

### 2.2 `FindConfiguration(Guid, CfgType = None)`

```python
from EfiPy2.Lib.gStConfiguration import FindConfiguration

TableAddr = FindConfiguration(Guid)
TableObj  = FindConfiguration(Guid, CfgType)
```

- **參數**：
  - `Guid`（必填）：欲搜尋的目標 GUID，型別必須為 `EfiPy.EFI_GUID`。
  - `CfgType`（選填，預設為 `None`）：目標表格對應的 `ctypes` / `EfiPy.Structure` 類別。
- **回傳值**：
  - 若找到符合 `VendorGuid == Guid` 的項目：
    - 當 `CfgType` 為 `None`：回傳 `VendorTable` 原始位址（`int`）。
    - 當指定 `CfgType`：內部呼叫 `CfgType.from_address(VendorTable)`，直接回傳映射至該記憶體位址的結構體物件。
  - 若未找到符合的 GUID：回傳 `None`。
- **例外**：
  - 若 `Guid` 為 `None` 或其型別不是 `EfiPy.EFI_GUID`，會拋出 `TypeError`。

---

## 3. `StConfigurationSample.py` 程式架構解析

### 3.1 函式總覽

| 函式名稱 | 對應範例 | 說明 |
|---|---|---|
| `LookupGuidName()` | 輔助函式 | 將 `EFI_GUID` 對照 `KNOWN_CONFIG_TABLES` 轉換為可讀的表格名稱 |
| `DemoRetrieveConfiguration()` | Demo 1 | 使用 `RetrieveConfiguration()` 列舉所有 Configuration Table |
| `DemoFindConfigurationAddress()` | Demo 2 | 使用 `FindConfiguration(Guid)` 僅取得表格位址，並示範查無資料回傳 `None` |
| `DemoFindConfigurationStruct()` | Demo 3 | 使用 `FindConfiguration(Guid, CfgType)` 直接映射為 EfiPy2 結構體並讀取欄位 |
| `DemoInvalidGuidHandling()` | Demo 4 | 示範傳入非 `EFI_GUID` 參數時捕捉 `TypeError` 的處理方式 |

---

### 3.2 已知 GUID 對照表（`KNOWN_CONFIG_TABLES` 與 `LookupGuidName()`）

由於 `EFI_SYSTEM_TABLE.ConfigurationTable` 中僅存放 GUID 與位址，不包含名稱字串，範例程式先從 `EfiPy2.MdePkg.Guid.*` 匯入常見的標準 UEFI Configuration Table GUID（如 ACPI 1.0/2.0、SMBIOS 2.x/3.0、MPS、DXE Services、HOB List、Debug Image Info、Memory Attributes、RT Properties、ESRT），組成 `KNOWN_CONFIG_TABLES` 清單。

`LookupGuidName(TargetGuid)` 透過 `TargetGuid == KnownGuid` 進行 `EFI_GUID` 值比對：
- 若命中已知項目，回傳對應描述字串（例如 `"ACPI 2.0+ Table (RSDP)"`）。
- 若未收錄（例如平台或晶片組廠商自訂的 OEM 表格），則回傳 `"Unknown / Vendor-Specific"`。

---

### 3.3 Demo 1：`DemoRetrieveConfiguration()` — 列舉所有組態表

```python
Cfgs = RetrieveConfiguration ()
for Index, (VendorGuid, VendorTable) in enumerate (Cfgs):
  Name = LookupGuidName (VendorGuid)
  print (f"{Index:3d}  {str (VendorGuid):<38}  0x{VendorTable:016X}  {Name}")
```

- 呼叫 `RetrieveConfiguration()` 取得系統中所有已安裝的組態表清單。
- 印出總筆數以及每一筆項目的索引、`VendorGuid`、`VendorTable` 十六進位位址與對應描述。
- 此模式適合用於盤點系統目前公開了哪些 UEFI 表格，或進行系統組態除錯。

---

### 3.4 Demo 2：`DemoFindConfigurationAddress()` — 僅查詢表格位址

```python
TableAddr = FindConfiguration (Guid)
if TableAddr is None:
  print (f"  {Label:<24}: Not Found (None)")
else:
  print (f"  {Label:<24}: 0x{TableAddr:016X}")
```

- 呼叫 `FindConfiguration(Guid)` 且省略 `CfgType`。
- 範例中依序查詢 `gEfiAcpi20TableGuid`、`gEfiSmbios3TableGuid`、`gEfiHobListGuid`，以及一組刻意構造且不存在的 `NonExistentSampleGuid`。
- 展示兩個重點：
  1. 找到時回傳整數位址（可供後續自行進行位元組傾印、偏移計算或動態結構映射）。
  2. 找不到時回傳 `None`，呼叫端應先檢查 `is None` 再使用位址。

---

### 3.5 Demo 3：`DemoFindConfigurationStruct()` — 查詢並直接映射為結構體

此範例展示 `FindConfiguration(Guid, CfgType)` 最常見的實務用法，包含五個子範例：

1. **ACPI 2.0+ RSDP（`3.1`）**
   - 傳入 `gEfiAcpi20TableGuid` 與 `EFI_ACPI_2_0_ROOT_SYSTEM_DESCRIPTION_POINTER`。
   - 直接讀取 `Rsdp.Signature`、`Rsdp.Revision`、`Rsdp.OemId`、`Rsdp.RsdtAddress` 與 `Rsdp.XsdtAddress`，並示範以 `EfiPy.addressof(Rsdp)` 反查結構體所在記憶體位址。
2. **SMBIOS Entry Point（`3.2`）**
   - 示範常見的**新舊版本備援查詢模式**：先以 `gEfiSmbios3TableGuid` 搭配 `SMBIOS_TABLE_3_0_ENTRY_POINT` 查詢 SMBIOS 3.0+，並檢查 `AnchorString == b'_SM3_'`；若不存在則退回查詢 `gEfiSmbiosTableGuid`（SMBIOS 2.x，`SMBIOS_TABLE_ENTRY_POINT`，`AnchorString == b'_SM_'`）。
3. **RT Properties Table（`3.3`）**
   - 查詢 UEFI 2.8+ 引入的 `gEfiRtPropertiesTableGuid` 並映射為 `EFI_RT_PROPERTIES_TABLE`，印出 `Version`、`Length` 與 `RuntimeServicesSupported` 位元遮罩。
4. **Debug Image Info Table Header（`3.4`）**
   - 查詢 `gEfiDebugImageInfoTableGuid` 並映射為 `EFI_DEBUG_IMAGE_INFO_TABLE_HEADER`，印出 `UpdateStatus` 與 `TableSize`。
5. **System Resource Table / ESRT（`3.5`）**
   - 查詢 `gEfiSystemResourceTableGuid` 並映射為 `EFI_SYSTEM_RESOURCE_TABLE`，印出 `FwResourceCount`、`FwResourceCountMax` 與 `FwResourceVersion`。

> [!NOTE]
> 不同平台或 QEMU/OVMF 韌體版本不一定會同時提供所有表格（例如部分環境可能沒有安裝 ESRT 或 RT Properties Table）。範例程式對每一項查詢都加上 `if ... is not None:` 判斷，確保在任何 UEFI 環境都能安全執行。

---

### 3.6 Demo 4：`DemoInvalidGuidHandling()` — 參數型別驗證

```python
for BadGuid in (None, "8868E871-E4F1-11D3-BC22-0080C73C8881"):
  try:
    FindConfiguration (BadGuid)
  except TypeError as Err:
    print (f"  FindConfiguration({BadGuid!r}) raised TypeError -> {Err}")
```

- `FindConfiguration()` 內部會嚴格檢查 `Guid is None or type(Guid) is not EfiPy.EFI_GUID`。
- 即使傳入格式正確的 GUID 字串（`str`）也會觸發 `TypeError`，必須先轉為 `EfiPy.EFI_GUID` 實例才能查詢。

---

## 4. 執行方式與預期輸出範例

### 4.1 UEFI Shell 執行指令

切換至範例程式所在目錄後，透過 EfiPy2 的 Python 直譯器執行：

```shell
FS0:\Efi\Apps\EfiPy2Sample> python StConfigurationSample.py
```

### 4.2 預期輸出範例

實際內容會依主機板／OVMF 韌體配置而異，以下為典型輸出格式示意：

```text
======================================================================
[Demo 1] RetrieveConfiguration() - Enumerate All Configuration Tables
======================================================================
Total Configuration Table Entries: 9

Idx  VendorGuid                              VendorTable         Description
--------------------------------------------------------------------------------------------
  0  {7739F24C-93D7-11D4-9A3A-0090273FC14D}  0x000000007F2A1018  HOB List
  1  {05AD34BA-6F02-4214-952E-4DA0398E2BB9}  0x000000007F2B0018  DXE Services Table
  2  {49152E77-1ADA-4764-B7A2-7AFEFED95E8B}  0x000000007EA12018  Debug Image Info Table
  3  {8868E871-E4F1-11D3-BC22-0080C73C8881}  0x000000007F7FE014  ACPI 2.0+ Table (RSDP)
  4  {EB9D2D30-2D88-11D3-9A16-0090273FC14D}  0x000000007F7FE000  ACPI 1.0 Table (RSDP)
  5  {F2FD1544-9794-4A2C-992E-E5BBCF20E394}  0x000000007E9F0000  SMBIOS 3.0+ Table
  ...

======================================================================
[Demo 2] FindConfiguration(Guid) - Retrieve Raw Table Address
======================================================================
  gEfiAcpi20TableGuid     : 0x000000007F7FE014
  gEfiSmbios3TableGuid    : 0x000000007E9F0000
  gEfiHobListGuid         : 0x000000007F2A1018
  NonExistentSampleGuid   : Not Found (None)

======================================================================
[Demo 3] FindConfiguration(Guid, CfgType) - Map to EfiPy2 Structure
======================================================================
--- 3.1 ACPI 2.0+ RSDP ---
  Address     : 0x000000007F7FE014
  Signature   : b'RSD PTR '
  Revision    : 2
  OemId       : BOCHS 
  RsdtAddress : 0x7F7FC000
  XsdtAddress : 0x000000007F7FD000

--- 3.2 SMBIOS Entry Point ---
  Version          : SMBIOS 3.0 (3.0 Entry Point)
  AnchorString     : b'_SM3_'
  TableAddress     : 0x000000007E9E0000
  TableMaximumSize : 512 bytes

--- 3.3 RT Properties Table ---
  RT Properties Table not found.

--- 3.4 Debug Image Info Table Header ---
  UpdateStatus : 0x00000000
  TableSize    : 42

--- 3.5 System Resource Table (ESRT) ---
  ESRT not found.

======================================================================
[Demo 4] FindConfiguration() - Parameter Type Validation (TypeError)
======================================================================
  FindConfiguration(None) raised TypeError -> Parameter Guid (None) has to be EFI_GUID type
  FindConfiguration('8868E871-E4F1-11D3-BC22-0080C73C8881') raised TypeError -> Parameter Guid (8868E871-E4F1-11D3-BC22-0080C73C8881) has to be EFI_GUID type
```

---

## 5. 使用注意事項與最佳實務

1. **唯讀操作原則**
   - `FindConfiguration(Guid, CfgType)` 內部使用 `CfgType.from_address(VendorTable)`，回傳物件直接對應系統實體記憶體。請僅作讀取用途，切勿隨意修改欄位內容，以免破壞 UEFI 韌體表格或導致系統異常。
2. **務必檢查 `None` 回傳值**
   - 並非所有平台都會安裝相同的 Configuration Table（例如舊平台可能僅有 ACPI 1.0 或 SMBIOS 2.x），存取欄位前應先確認回傳值非 `None`，並視需要驗證表格簽章（如 `AnchorString`、`Signature`）。
3. **GUID 型別須為 `EfiPy.EFI_GUID`**
   - 建議直接匯入 `EfiPy2.MdePkg.Guid.*` 內已定義的標準 GUID 變數，或使用 `EfiPy.EFI_GUID(...)` 建立自訂 GUID，避免傳入字串導致 `TypeError`。
4. **避免重複掃描**
   - `FindConfiguration()` 每次呼叫都會重新呼叫 `RetrieveConfiguration()` 走訪整個 `gST.ConfigurationTable`。若程式需要大量比對或批次處理所有表格，建議先呼叫一次 `RetrieveConfiguration()` 快取結果後再自行處理。
