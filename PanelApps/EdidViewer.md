# EdidViewer 使用手冊與規格解析說明 (User Manual & Specification Guide)

`EdidViewer.py` 是一支基於 **EfiPy2** Python 框架開發的 UEFI Shell 顯示器 EDID（Extended Display Identification Data）高階分析工具。本工具能夠自動探測平台連接的所有顯示設備，精確提取與解析原始二進位 EDID，並支援現代多媒體顯示器不可或缺的 **CTA-861**、**DisplayID** 及 **Block Map** 等擴充規格。

---

## 1. 快速入門與使用方式 (Usage Guide)

### 1.1 命令列語法 (CLI Syntax)

在 UEFI Shell 提示字元下，切換至程式所在目錄後執行：

```bash
python EdidViewer.py [選項]
```

### 1.2 參數說明表 (Options Reference)

| 參數 (長/短格式) | 預設 | 說明與功能 |
| :--- | :---: | :--- |
| `-h`, `--help`, `/?` | 否 | 印出命令列說明訊息與參數範例後結束。 |
| `-s`, `--summary` | **是** | **精簡摘要模式**：輸出最核心的顯示器硬體規格（名稱、解析度、介面、時序、音訊格式等），避免大量除錯結構洗掉終端畫面。 |
| `-v`, `--verbose` | 否 | **詳細除錯模式**：除摘要外，透過 ctypes `DumpStruct` 遞迴展開所有區塊的完整二進位資料結構樹，並輸出 Raw Hex Dump。 |
| `-d`, `--discovered` | **是** | 查詢 **`EFI_EDID_DISCOVERED_PROTOCOL`**（由硬體 DDC 匯流排探測到的原始 EDID）。 |
| `-a`, `--active` | 否 | 查詢 **`EFI_EDID_ACTIVE_PROTOCOL`**（韌體/GOP 驅動當前生效採用的 EDID，支援 Override / Fallback 比對）。 |
| `-x`, `--hex` | 否 | 輸出各 EDID 區塊的 16 進位與 ASCII 對照圖（Raw Hex Dump）。 |
| `-b`, `--bdf <BDF>` | 否 | 依顯卡 PCI BDF 位址（如 `0000:00:02.0`）過濾特定顯示輸出通道。 |

### 1.3 常用執行範例 (Execution Examples)

1. **基本檢視（預設摘要模式）**：
   ```bash
   python EdidViewer.py
   ```
2. **深度檢視（完整 ctypes 結構展開與 Hex Dump）**：
   ```bash
   python EdidViewer.py -v
   ```
3. **比對韌體當前採用的 Active EDID**：
   ```bash
   python EdidViewer.py -a
   ```
4. **指定 PCI 顯示卡 BDF 過濾**（適用於多顯卡）：
   ```bash
   python EdidViewer.py -b 0000:00:02.0
   ```
5. **僅輸出原始二進位 Hex Dump**：
   ```bash
   python EdidViewer.py -x
   ```

---

### 1.4 自動化批次執行腳本 (`EdidViewer.nsh`)

為了方便在無操作介入的自動化測試環境中快速採集所有數據，本專案提供了 [EdidViewer.nsh](file://Efi/Apps/EfiPy2Sample/EdidViewer.nsh) 批次腳本。直接在 UEFI Shell 輸入 `EdidViewer.nsh`，腳本會依序將所有常用參數組合執行一遍，並將結果各自導出為獨立文字報表：

| 產生檔案名稱 | 對應執行指令 | 報表內容說明 |
| :--- | :--- | :--- |
| `EdidViewer_help.txt` | `python EdidViewer.py -h` | 完整 CLI 命令參數與說明文件。 |
| `EdidViewer_summary.txt` | `python EdidViewer.py -s` | 原始探測（Discovered）之精簡規格摘要。 |
| `EdidViewer_verbose.txt` | `python EdidViewer.py -v` | 原始探測之完整 ctypes 結構樹與 Hex Dump。 |
| `EdidViewer_active.txt` | `python EdidViewer.py -a` | 作用中（Active）配置之精簡規格摘要。 |
| `EdidViewer_active_verbose.txt` | `python EdidViewer.py -a -v` | 作用中配置之完整結構樹與 Hex Dump。 |
| `EdidViewer_discovered.txt` | `python EdidViewer.py -d` | 明確指定 Discovered 之規格摘要。 |
| `EdidViewer_discovered_verbose.txt` | `python EdidViewer.py -d -v` | 明確指定 Discovered 之完整結構樹與 Hex Dump。 |
| `EdidViewer_hex.txt` | `python EdidViewer.py -x` | 純 Raw EDID 二進位 Hex Dump 報表。 |

---

## 2. 涵蓋與遵循之技術標準 (Standards & Specifications)

`EdidViewer.py` 嚴格遵循業界官方硬體與韌體規範設計：

```mermaid
flowchart TD
    subgraph Firmware Layer
        U1["UEFI Specification 2.10"]
        U1 --> U2["EFI_EDID_DISCOVERED_PROTOCOL"]
        U1 --> U3["EFI_EDID_ACTIVE_PROTOCOL"]
        U1 --> U4["EFI_EDID_OVERRIDE_PROTOCOL"]
        U1 --> U5["EFI_DEVICE_PATH_PROTOCOL & EFI_PCI_IO_PROTOCOL"]
    end
    
    subgraph Base Video Layer
        V1["VESA E-EDID Standard v1.3 / v1.4"]
        V1 --> V2["128-byte Base Block (Block 0)"]
        V2 --> V3["PNP Manufacturer ID (16-bit compressed ASCII)"]
        V2 --> V4["Established & Standard Timings"]
        V2 --> V5["Detailed Timing Descriptors (18-byte DTD)"]
        V2 --> V6["Monitor Descriptors (Name 0xFC, S/N 0xFF, Range Limits 0xFD)"]
    end
    
    subgraph Extension Blocks
        E1["CTA-861-E / G / H (Tag 0x02)"]
        E2["VESA DisplayID v1.3 / v2.0 (Tag 0x70, 0x71)"]
        E3["VESA EDID Block Map (Tag 0xF0)"]
        
        E1 --> E11["Video Data Block (SVD / VICs)"]
        E1 --> E12["Audio Data Block (Multi-SAD 3-byte alignment)"]
        E1 --> E13["Speaker Allocation (Tag 4)"]
        E1 --> E14["HDMI 1.4b VSDB (0x000C03) & HDMI 2.0 HF-VSDB (0xC45DD8)"]
        E1 --> E15["CTA Detailed Timing Descriptors (Native DTD flag)"]
        
        E2 --> E21["Type VII Timings, Adaptive-Sync, Tiled Display Topology"]
        E3 --> E31["126-Block Tag Map Indexing"]
    end
```

### 2.1 UEFI Specification (韌體協定層)
- **`EFI_EDID_DISCOVERED_PROTOCOL`**：提供顯示控制器自硬體 DDC 讀取的原始 EDID。
- **`EFI_EDID_ACTIVE_PROTOCOL`**：提供作業系統與開機環境實際運作採用的 EDID。
- **`EFI_EDID_OVERRIDE_PROTOCOL`**：偵測韌體或平台平台政策是否注入了覆寫 EDID（支援 `DontOverride` 與 `EnableHotPlug` 屬性解析）。
- **`EFI_DEVICE_PATH_PROTOCOL` & `EFI_PCI_IO_PROTOCOL`**：透過最長前綴匹配（Longest Prefix Match）將抽象的顯示輸出端點回溯至顯卡之實體 PCI 階層（Segment:Bus:Device.Function）。

### 2.2 VESA E-EDID Standard Release A (基礎區塊，Block 0)
- **規範版本**：v1.3（廣泛用於 1080p 傳統顯示器）與 v1.4（現代 4K/HDR 顯示器標準）。
- **固定標頭**：8 位元組魔術常數 `00 FF FF FF FF FF FF 00`。
- **PNP ID 解碼**：壓縮於 16-bit 內的 3 碼大寫 ASCII 廠商縮寫（如 `CMN`、`GSM`、`DEL`）。
- **時序規格**：
  - **Established Timings**：Byte 35~37 既定標準解析度點陣。
  - **Standard Timings**：Byte 38~53 的 8 組 2-byte 長寬比與刷新率結構。
  - **Detailed Timing Descriptors (DTD)**：18 位元組之像素點時脈、有效與消隱像素、前肩與同步脈衝寬度。

### 2.3 CTA-861 (CEA-861-E / G / H，Tag `0x02`)
消費電子影音設備標準，用於 HDMI 與 DisplayPort 傳輸：
- **Data Block Collection (DBC)**：走訪不同 Tag 之資料區塊（視訊 SVD、音訊 SAD、揚聲器、廠商自訂 VSDB）。
- **Audio Data Block (ADB)**：支援多組 3-byte 短音訊描述符（SAD），解碼 LPCM、AC-3、DTS 等格式、聲道數、取樣率（32~192kHz）與位元深度（16/20/24-bit）。
- **Vendor-Specific Data Block (VSDB)**：
  - **HDMI 1.4b**（IEEE OUI `0x000C03`）：解析 CEC 實體位址（如 `1.0.0.0`）、3D 支援、最大 TMDS 時脈。
  - **HDMI 2.0 HF-VSDB**（IEEE OUI `0xC45DD8`）：解析最大字元速率（Mcsc）。
- **CTA DTDs**：自 `DtdBeginOffset` 開始之時序結構，並依整份 EDID 累計的 `NativeFormatNumber` 總數標註 `[Native]`。

### 2.4 VESA DisplayID Standard (v1.3 / v2.0，Tag `0x70`, `0x71`)
針對高階 4K/8K、高更新率（144Hz~540Hz）、可變更新率（Adaptive-Sync）與多面板拼接（Tiled Display）之現代擴充標準。

### 2.5 VESA EDID Block Map Extension (Tag `0xF0`)
當顯示器具備 3 個或更多擴充區塊（總長度 $\ge 384$ Bytes）時，透過此區塊提供後續 126 個區塊的 Tag 索引陣列。

---

## 3. 輸出報表詳細欄位解讀 (Output Interpretation)

### 3.1 精簡摘要報表（Summary Mode 範例與解讀）

以下以雙螢幕筆電實機（內建 eDP 面板 `CMN` + 外接 HDMI 4K 電視 `LG TV SSCR2`）之 `EdidViewer_summary.txt` 輸出為例：

```text
Searching EFI_EDID_DISCOVERED_PROTOCOL... Found 2 display device(s).
==================================================================
Device Path:         PciRoot(0x0)/Pci(0x2,0x0)/AcpiAdr(0x80011400)
PCI BDF:             0000:00:02.0 (Intel Corporation 11th Gen Core Processor GT2 [Iris Xe Graphics] [8086:9a49])
EDID Protocol:       EFI_EDID_DISCOVERED_PROTOCOL
EDID Match:          Identical to Active EDID
Manufacture ID:      CMN
Product Code:        0x15F5 (5621)
Serial Number (Int): 0x00000000 (0)
Manufacture Date:    2017/WW15
EDID version:        1.4
Screen Dimensions:   34cm x 19cm
Native resolution:   1920X1080p@60Hz
Video Interface:     DisplayPort, 6 bpc
Extension Blocks:    0
Base Checksum:       OK
==================================================================
Device Path:         PciRoot(0x0)/Pci(0x2,0x0)/AcpiAdr(0x80012310)
PCI BDF:             0000:00:02.0 (Intel Corporation 11th Gen Core Processor GT2 [Iris Xe Graphics] [8086:9a49])
EDID Protocol:       EFI_EDID_DISCOVERED_PROTOCOL
Manufacture ID:      GSM
Product Code:        0x0001 (1)
Monitor Name:        LG TV SSCR2
Serial Number (Int): 0x01010101 (16843009)
Manufacture Date:    2021/WW1
EDID version:        1.3
Screen Dimensions:   160cm x 90cm
Native resolution:   3840X2160p@30Hz
Detailed Timing #2:  1920X1080p@60Hz (148.50 MHz)
Established Timings: 720x400@70Hz, 640x480@60Hz, 800x600@60Hz, 1024x768@60Hz
Standard Timings:    640x480@60Hz, 800x600@60Hz, 1024x768@60Hz, 1152x864@60Hz, 1280x1024@60Hz, 1920x1080@60Hz
Video Interface:     Digital (HDMI 1.4b)
Extension Blocks:    1
Base Checksum:       OK

--- Extension Block 1: CTA-861 (Tag 0x02, Checksum: OK) ---
  CTA-861 Revision:    3
  Native DTD Count:    1
  Supported Features:  Basic Audio, YCbCr 4:4:4, YCbCr 4:2:2, Underscan
  Video Data (VICs):   VIC 95, VIC 16, VIC 31, VIC 4, VIC 19, VIC 5, VIC 20, VIC 3, VIC 2, VIC 18, VIC 32, VIC 33, VIC 34, VIC 21, VIC 1, VIC 93, VIC 94, VIC 98, VIC 99, VIC 100, VIC 63, VIC 64
  Audio Formats:       LPCM 2ch (32k/44.1k/48k/96k/192k, 16-bit, 20-bit, 24-bit); AC-3 6ch (32k/44.1k/48k); E-AC-3 6ch (32k/44.1k/48k)
  Vendor Specific:     HDMI 1.4b (OUI: 0x000C03, Physical Address: 1.0.0.0, Max TMDS: 300 MHz)
  Detailed Timings (1):
    Timing #1: 1360x768p@60Hz (85.50 MHz)
```

#### 核心欄位說明表

| 輸出欄位名稱 | 來源位移/標準 | 說明與解析邏輯 |
| :--- | :--- | :--- |
| **Device Path** | UEFI Device Path | 韌體指派給該顯示端點的完整拓樸路徑。 |
| **PCI BDF** | PCI I/O Protocol | 實體顯示控制器位址（Segment:Bus:Device.Function）與顯卡晶片名稱。 |
| **EDID Protocol** | UEFI Protocol | 當前讀取的協定來源（Discovered 或 Active）。 |
| **EDID Match** | 跨協定比對 | 若該 Handle 同時安裝 Discovered 與 Active，則比對兩者是否完全相同；不符時標註 `[Override/Fallback active!]`。 |
| **Manufacture ID** | Base Block 0x08 | 3 碼 PNP 廠商字串（如 `CMN` 代表 Chimei Innolux，`GSM` 代表 LG Electronics）。 |
| **Product Code** | Base Block 0x0A | 廠商自訂的 16-bit 產品型號代碼。 |
| **Monitor Name** | DTD Tag 0xFC | 由 Detailed Timing #2~#4 提取之 ASCII 顯示器商用名稱（如 `LG TV SSCR2`）。 |
| **Serial Number** | DTD Tag 0xFF / Base Block 0x0C | 若有 Tag `0xFF` 則顯示為 `Serial Number (Str)`；否則顯示 Base Block 32-bit 整數 `Serial Number (Int)`。 |
| **Manufacture Date** | Base Block 0x10 | 製造年週（`年份 = 數值 + 1990`，若週別為 `0xFF` 則標示為 Model Year）。 |
| **Screen Dimensions**| Base Block 0x15 | 可視螢幕寬度與高度（公分），或依 EDID 1.4 解析長寬比例。 |
| **Native resolution** | Base Block DTD #1 | 首選原生解析度與更新率，標註 `p`（逐行）或 `i`（交錯掃描）。 |
| **Detailed Timing #2+**| Base Block DTD #2~#4 | Base Block 中除首選時序外的其餘詳細時序與像素時脈（如 `1920X1080p@60Hz (148.50 MHz)`）。 |
| **Established Timings**| Base Block 0x23 | 傳統 VESA 既定時序列表。 |
| **Standard Timings** | Base Block 0x26 | 螢幕額外支援的標準時序清單。 |
| **Video Interface** | Base Block 0x14 / CTA VSDB | 訊號類型（類比/數位）、介面版本（DisplayPort / HDMI 1.4b 等）與色深（如 `6 bpc`）。 |
| **Base Checksum** | Base Block 0x7F | 128 位元組總和對 256 取餘數；`OK` 表示資料完整無雜訊。 |

---

### 3.2 擴充區塊解析（CTA-861 / DisplayID / Block Map）

#### 1. CTA-861 擴充區塊 (Tag `0x02`)
- **Native DTD Count**：宣告**整份 EDID**（自 Base Block 第一組 DTD 起連續計算）共有幾組 DTD 屬於原生最佳解析度。
- **Supported Features**：Basic Audio（音訊基礎支援）、YCbCr 4:4:4、YCbCr 4:2:2 色彩採樣、Underscan（過掃描保護）。
- **Video Data (VICs)**：Short Video Descriptors（SVD），對應 CTA 視訊代碼（如 VIC 95 代表 3840x2160p@30Hz，VIC 16 代表 1080p@60Hz，VIC 4 代表 720p@60Hz）。
- **Audio Formats**：Short Audio Descriptors（SAD），列出支援的音訊格式（如 LPCM、AC-3、E-AC-3）、聲道數、取樣率與位元深度。
- **Speaker Allocations**：揚聲器配置（如 FL/FR 前左/前右、LFE 重低音、FC 中置）。
- **Vendor Specific (VSDB)**：HDMI 1.4b / 2.0 專屬資訊（CEC 實體位址如 `1.0.0.0`、Max TMDS 時脈如 `300 MHz`）。
- **Detailed Timings**：列出擴充區塊內所有額外時序；若整份 EDID 累計順序仍在 `Native DTD Count` 範圍內則標註 `[Native]`。

#### 2. DisplayID 擴充區塊 (Tag `0x70` / `0x71`)
針對現代 4K/8K、高更新率（144Hz~540Hz）、FreeSync/G-Sync 可變更新率（VRR）與多面板拼接（Tiled Display）之高階電競顯示器，支援多區塊（384 或 512 位元組）走訪：
- 輸出 **DisplayID Version**（如 `v1.3`、`v2.0`）。
- 輸出 **Section Payload** 有效載荷長度與 **Product Type**（如 `Display Device (Stand-alone)` 或 `Display Panel`）。
- 列出其內部之 **Data Blocks** 清單（如 Type VII Timing、Adaptive-Sync、Tiled Display 等）。
- **Adaptive-Sync (VRR) 範圍解碼**：若包含 Tag `0x22` 或 `0x13`，自動計算並輸出可變更新率範圍（例如 `48Hz - 240Hz`）。
- **高刷新率詳細時序解碼**：若包含 Tag `0x20`（Type VII Detailed Timing）或 Tag `0x03`（Type I Detailed Timing），自動依 24-bit 點時脈解碼超高刷新率規格（例如 `2560x1440@240Hz (592.50 MHz) [Preferred]`、`3840x2160@144Hz`），首選時序自動標記 `[Preferred]`。
- **Verbose 模式**：動態建立 `DisplayIdStruct` 並完整傾印二進位結構樹。

#### 3. Block Map 擴充區塊 (Tag `0xF0`)
- 依序列出後續 126 個擴充區塊的型別映射（如 `Block #1: CTA-861`, `Block #2: DisplayID`）。

---

## 4. 常見疑難與資料解讀 FAQ

### Q1：為什麼同一個螢幕在不同主機或不同連接線下抓到的 EDID 長度不同？
* **解答**：這是顯示介面的物理差異。
  - **VGA (類比 RGB)**：通常僅回傳 128 位元組的 Base EDID（Extension Blocks = 0）。
  - **HDMI / DisplayPort (數位)**：會回傳至少 256 位元組（含 CTA-861 擴充區塊，提供音訊與 HDMI 規格）；高階電競螢幕更可能具備 DisplayID 擴充區塊（總長度達 384 或 512 位元組）。

---

## 5. 模組架構與檔案清單 (Project Structure)

| 檔案路徑 | 模組職責說明 |
| :--- | :--- |
| [EdidViewer.py](file:///Efi/Apps/EfiPy2Sample/EdidViewer.py) | 主程式：協定定位、PCI BDF 回溯、命令列解析、摘要格式化、動態 CTA/DisplayID/BlockMap 結構合成。 |
| [EdidViewer.nsh](file://Efi/Apps/EfiPy2Sample/EdidViewer.nsh) | 自動化批次執行腳本：循序執行所有參數並導出報表。 |
| [CtaExtension.py](file://Efi/StdLib/lib/python36.8/site-packages/EfiPy2/Lib/CtaExtension.py) | CTA-861 擴充規格模型庫：定義 CTA 標頭、DBC 標頭、SVD、SAD、Speaker Alloc、HDMI 1.4/2.0 VSDB 等結構體。 |
| [Edid.py](file://Efi/StdLib/lib/python36.8/site-packages/EfiPy2/Lib/Edid.py) | VESA EDID 基礎模型庫：定義 `EdidStruct`、`DetailedTiming`、`DetailedPixelTiming`、輸入/特性聯集型別。 |
| `StructDump.py` | 通用 ctypes 結構體反射轉儲工具（支援階層式樹狀縮排印出）。 |
| `HexDump.py` | 通用十六進位二進位轉儲工具。 |
