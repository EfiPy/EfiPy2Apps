# SmbiosViewer.py 分析文件

| 文件項目 | 說明 |
|---|---|
| 目標程式 | `SmbiosViewer.py` |
| 執行環境 | UEFI Shell + EfiPy2 |
| 存取模式 | Read-Only（唯讀） |
| 相依 UEFI Protocol | `EFI_SMBIOS_PROTOCOL` (`gEfiSmbiosProtocolGuid`) |
| 相依 EfiPy2 模組 | `EfiPy2.MdePkg.Protocol.Smbios`、`EfiPy2.MdePkg.Guid.SmBios`、`EfiPy2.MdePkg.IndustryStandard.SmBios`、`EfiPy2.Lib.HexDump`、`EfiPy2.Lib.EfiPySmbios`、`EfiPy2.Lib.EfiPySmbiosDecode`、`EfiPy2.Lib.gStConfiguration` |

---

## 1. 功能

`SmbiosViewer.py` 是一個在 UEFI Shell 環境下執行的 SMBIOS（System Management BIOS）表格傾印（Dump）工具，透過 EfiPy2 呼叫 UEFI `EFI_SMBIOS_PROTOCOL`，逐一列舉並解析系統中的所有 SMBIOS Record。

### 1.1 核心功能

1. **取得 SMBIOS 協定與版本資訊（含 Configuration Table 備援）**
   - 優先透過 `gBS.LocateProtocol` 定位 `gEfiSmbiosProtocolGuid`；若失敗（或指定 `--config-table`），透過 `EfiPy2.Lib.gStConfiguration.FindConfiguration()` 退回讀取 UEFI Configuration Table（優先 SMBIOS 3.0+，無則退回 2.x）。
   - 讀取並顯示系統 SMBIOS 的 `MajorVersion` 與 `MinorVersion`。
2. **列舉與篩選 SMBIOS 紀錄**
   - 以 `SMBIOS_HANDLE_PI_RESERVED` 為起始 Handle，迴圈呼叫 `EFI_SMBIOS_PROTOCOL.GetNext()`（或掃描 Configuration Table）取得每一筆 SMBIOS 結構，並支援依 Type／Handle 篩選。
3. **動態結構重構與標頭對應**
   - 透過 `EfiPy2.Lib.EfiPySmbios.SmbiosBuildStruct()` 依實際 `Hdr.Length` 與計數欄位動態重構含可變長度陣列與動態偏移欄位的 SMBIOS 結構，並防止越界讀取。
   - 標頭顯示 `Handle`、`DMI type`（附帶由 `EfiPySmbiosDecode` 解碼的 Type 名稱）與結構長度（`Length` bytes）。
4. **遞迴解析結構欄位與語意解碼（Structured Dump + Semantic Decode）**
   - 透過 `ctypes` 的 `_fields_` 反射機制，逐一走訪結構欄位並以縮排樹狀方式輸出：
     - 基本整數型別（`UINT8`、`UINT16`、`UINT32`、`UINT64`）與 `GUID`，預設透過 `EfiPy2.Lib.EfiPySmbiosDecode.DecodeSmbiosField()` 附加列舉名稱與單位換算（如 DDR5、16 GB、6400 MT/s、PCIe Gen 5 x16、完整 245 筆 CPU Family 等）；可使用 `--no-decode` 關閉。
     - SMBIOS 字串索引（`SMBIOS_TABLE_STRING`），索引 `0` 顯示 `[Not Specified]`，有效字串以 UTF-8 解碼並以雙引號 `"..."` 包覆。
     - 巢狀 `Structure` / `Union`、位元欄位（Bitfield）以及基本型別／結構體／聯集／巢狀陣列。
5. **原始位元組傾印（RAW Hex Dump）**
   - 依據 `SmbiosHdr.Length` 擷取結構區段（Formatted Section）的原始位元組，並透過 `HexDump()` 以十六進位與 ASCII 對照格式輸出。
6. **字串表傾印（Strings Dump）**
   - 在記憶體安全邊界內掃描結構區段後方以 NULL 結尾的 Unformatted String Section，建立字串清單並逐一編號以雙引號列印。

### 1.2 主要函式架構

| 函式／模組 | 職責 |
|---|---|
| `SmbiosBuildStruct()`（`EfiPy2.Lib.EfiPySmbios`） | 依實際 `Hdr.Length` 與計數欄位，從 `SmBios.py` 動態重構含可變長度陣列與動態偏移欄位的 SMBIOS 結構 |
| `DecodeSmbiosTypeName()` / `DecodeSmbiosField()`（`EfiPy2.Lib.EfiPySmbiosDecode`） | 提供 SMBIOS Type 名稱對照、各主要 Type 列舉值查表（含完整 245 筆 CPU Family）與單位／位元公式語意解碼 |
| `SmbiosDumpMain()` | 單筆 SMBIOS Record 的主進入點，負責呼叫 `SmbiosBuildStruct()`、建立字串表，並依旗標控制輸出結構內容、語意解碼、RAW 資料與字串列表 |
| `SmbiosBuildStrings()` | 在邊界上限內（`MaxStrings = 255`、`MaxBytes = 4096`）掃描 NULL 結尾字串並回傳字串清單 |
| `SmbiosDumpStruct()` | 統一遞迴傾印一般欄位（2-tuple）與位元欄位（3-tuple）結構體及聯集，執行 `Hdr.Length` 邊界檢查並派發至 `SmbiosDumpDict` 與解碼器 |
| `SmbiosDumpArray()` | 傾印基本型別、`GUID`、巢狀 `Structure` / `Union` 及多維陣列 |
| `SmbiosDumpString()` / `SmbiosDumpUint*()` / `SmbiosDumpGuid()` | 透過 `SmbiosDumpDict` 派發的各型別格式化與語意解碼輸出函式 |
| `SmbiosDumpFromConfigTable()` | 透過 `EfiPy2.Lib.gStConfiguration.FindConfiguration()` 由 Configuration Table 讀取 SMBIOS 3.0+ / 2.x 表格之備援路徑 |
| `ParseArgs()` / `RunViewer()` | 解析命令列參數、套用 Type／Handle 篩選條件與控制標準輸出或檔案輸出 |

---

## 2. 目的

1. **UEFI 環境下的 SMBIOS 檢視與除錯工具**
   - 在進入作業系統之前（Pre-OS / UEFI Shell 階段），讓 BIOS / 韌體與驗證工程師可直接檢查主機板所產生的 SMBIOS 表格內容（如 BIOS 版本、主機板資訊、CPU、記憶體 DIMM、PCIe Slot、IPMI、Firmware Inventory 與 OEM 表格），不需依賴 OS 端工具（如 Linux `dmidecode`）。
2. **比對結構解析與原始位元組（RAW Verification）**
   - 同時輸出「欄位解析結果」、「RAW Hex Dump」與「Strings 表」，方便工程師核對 BIOS 填寫的欄位偏移量、字串索引與位元旗標是否符合 DMTF SMBIOS 規格。
3. **EfiPy2 框架的範例程式（Sample Code）**
   - 示範如何在 EfiPy2 中定位並操作 UEFI Protocol（`LocateProtocol`、`GetNext`）、進行 `ctypes` 指標與 `Union` 型別轉換（`SMBIOS_STRUCTURE_POINTER`），以及利用 Python 反射（`_fields_`）動態展開 C 語言結構體。

---

## 3. 命令列參數與使用方式

### 3.1 基本語法

```shell
python SmbiosViewer.py [options]
```

不帶任何參數直接執行時，預設會透過 `EFI_SMBIOS_PROTOCOL`（失敗時自動退回 Configuration Table）輸出所有 SMBIOS Record 的 **結構欄位（Content）**、**原始位元組（RAW）** 與 **字串表（Strings）**。

### 3.2 參數一覽表

| 參數 | 簡寫 | 說明 |
|---|---|---|
| `--help` | `-h`, `/?` | 顯示命令列說明訊息並結束（結束碼 `0`） |
| `--type <T1[,T2,...]>` | `-t` | 依 SMBIOS Type 篩選紀錄；支援十進位與 `0x` 十六進位、逗號分隔（如 `-t 0,4,17`）及多次重複指定（如 `-t 0 -t 0xDD`） |
| `--handle <H1[,H2,...]>` | `-H` | 依 SMBIOS Handle 篩選紀錄；支援十進位與 `0x` 十六進位、逗號分隔及多次重複指定（如 `-H 0x0000,0x0014`） |
| `--list` | `-l` | 僅列出每筆紀錄的標頭摘要（`Handle`、`DMI type`、`Length`），等同 `--no-content --no-raw --no-strings` |
| `--no-content` | — | 關閉結構化欄位展開輸出 |
| `--no-raw` | — | 關閉 RAW Hex Dump 輸出 |
| `--no-strings` | — | 關閉 Strings 字串表輸出 |
| `--no-decode` | — | 關閉 `EfiPySmbiosDecode` 語意解碼（僅顯示原始 Type 編號與十六進位數值） |
| `--config-table` | — | 跳過 `EFI_SMBIOS_PROTOCOL`，強制直接從 `EFI_SYSTEM_TABLE` Configuration Table 讀取 SMBIOS（優先 3.0+，無則退回 2.x） |
| `--output <FILE>` | `-o` | 將完整輸出（含 `HexDump`）以 UTF-8 寫入指定檔案，而非印出至標準輸出 |

> [!TIP]
> 當同時指定 `-t` 與 `-H` 時，兩者以 **AND** 條件交集篩選；若沒有任何紀錄符合條件，程式會提示 `No matching SMBIOS records found.`。

### 3.3 常用執行範例

```shell
# 1. 預設模式：完整傾印所有 SMBIOS 紀錄（Content + RAW + Strings）
python SmbiosViewer.py

# 2. 僅列出系統中所有 SMBIOS Handle 與 Type 清單
python SmbiosViewer.py -l

# 3. 只檢視 BIOS (Type 0)、System (Type 1)、Processor (Type 4) 與 Memory Device (Type 17)
python SmbiosViewer.py -t 0,1,4,17

# 4. 篩選指定 Type 並關閉 RAW Hex Dump 以提升閱讀性
python SmbiosViewer.py -t 0,1,17 --no-raw

# 5. 僅檢視特定 Type 的 RAW 原始位元組
python SmbiosViewer.py -t 0 --no-content --no-strings

# 6. 依 Handle 精準查詢單筆紀錄（支援十六進位）
python SmbiosViewer.py -H 0x0014

# 7. 強制改由 UEFI Configuration Table 讀取（不透過 EFI_SMBIOS_PROTOCOL）
python SmbiosViewer.py --config-table

# 8. 使用內建 -o 參數直接輸出至文字檔
python SmbiosViewer.py -t 0,1 -o SmbiosViewer_output.txt

# 9. 關閉語意解碼，僅顯示純原始十六進位數值
python SmbiosViewer.py -t 17 --no-decode
```

### 3.4 批次測試腳本（`SmbiosViewer.nsh`）

目錄內附有 UEFI Shell 批次腳本 `SmbiosViewer.nsh`，可一次依序執行上述 9 種常用參數組合並將結果分別儲存為對應的 `.txt` 檔案，方便進行回歸測試與輸出比對：

```shell
FS0:\Efi\Apps\EfiPy2Sample> SmbiosViewer.nsh
```