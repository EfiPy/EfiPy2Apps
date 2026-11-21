# PciBarCheck.py 設計提案與規範說明 (Proposal & Specification)
(AI生成文件)

## 一、 設計目的與背景
本工具旨在 UEFI Shell 環境下，檢查 BIOS Source Code 開發所配置的 PCI/PCIe BAR (Base Address Register) 與 Bridge Window (I/O, Non-Prefetchable MMIO, Prefetchable MMIO) 的配置是否正確合理。
本工具定位為「驗證與診斷工具」，並非重新規劃 Layout，其目的是快速揪出常見的 BIOS 配置錯誤：
1. **未依 Size 自然對齊 (Misalignment)**：`Base % Size != 0`。
2. **多設備位址重疊衝突 (Overlap / Collision)**：包含全包含或交錯重疊。
3. **超出 Bridge 視窗邊界 (Out of Bridge Bounds)**：
   - Endpoint BAR 超出直接上游 Bridge 或任何**上游祖先 Bridge (Ancestor Root Port/Switch)** 的視窗範圍。
   - **子 Bridge 視窗超出父 Bridge 視窗 (Nested Bridge Violation)**：如 Switch Downstream Port 的 Memory Window 超出 Root Port 的 Memory Window。
4. **視窗停用判定 (Disabled Windows)**：依 PCI 規範正確識別 Limit < Base 之合法停用視窗，並防止下游設備被無效視窗阻斷。

---

## 二、 核心檢查規則 (Validation & Conflict Rules)

腳本在驗證階段執行完整的 **8 大核心驗證維度健全性與衝突檢測**：

| 規則項目 | 檢查邏輯 | 判定條件 |
| :--- | :--- | :--- |
| **1. 跨越 4GB 邊界檢查 (4GB Boundary)** | 任何 32-bit/64-bit BAR 或 Bridge Window 絕不能橫跨 4GB 邊界。 | $Base < 4\text{GB} \le Limit$ $\rightarrow$ **FAIL** (Crosses 4GB boundary) |
| **2. 自然對齊 (Alignment)** | PCI 規範要求 BAR Base 必須依據其 Size 自然對齊。 | `Base % Size == 0` $\rightarrow$ **PASS**<br>`Base % Size != 0` $\rightarrow$ **FAIL** (Misaligned) |
| **3. 多層巢狀 Bridge 視窗包含 (Nested Bridges)** | 子 Bridge 視窗必須完全落在父 Bridge 視窗內，直至 Root Port。 | $P.Base \le C.Base \le C.Limit \le P.Limit$ $\rightarrow$ **PASS**<br>超出祖先視窗 $\rightarrow$ **FAIL** (Exceeds Ancestor Bridge) |
| **4. 視窗停用判定 (Disabled Windows)** | 依 PCI Bridge 規範，Limit < Base 為硬體標準停用該視窗之機制。 | Limit < Base $\rightarrow$ **DISABLED** (正常停用視窗)<br>若下游設備 BAR 依賴該視窗 $\rightarrow$ **FAIL** (Blocked by Ancestor Bridge) |
| **5. Endpoint 全祖先鏈路驗證 (Ancestor Chain)** | Endpoint BAR 必須落在從直接上游 Bridge 到 Root Port 的**每一層祖先視窗**內。 | 全鏈路皆通過 $\rightarrow$ **PASS**<br>任一層受阻 $\rightarrow$ **FAIL** (Blocked by Ancestor Bridge) |
| **6. 同級 Bridge 視窗碰撞 (Peer Bridge Collision)** | 互無從屬關係的獨立/同級 Bridge（如多個 Root Port），同空間視窗不可打架。 | $Win_A \cap Win_B = \emptyset$ $\rightarrow$ **PASS**<br>發生交疊 $\rightarrow$ **FAIL** (Peer Bridge Window Collision) |
| **7. 獨立 BAR 與 Bridge 視窗衝突** | 非該 Bridge 下游的獨立設備 BAR，不可分配進該 Bridge 視窗內。 | $BAR_{unrelated} \cap Win_{Bridge} = \emptyset$ $\rightarrow$ **PASS**<br>撞進視窗 $\rightarrow$ **FAIL** (Unrelated BAR vs Bridge Collision) |
| **8. 全域 BAR-to-BAR 重疊與未分配檢測** | 相同空間 BAR 不可重疊；硬體需要容量但 Base 為 0 判定為分配失敗。 | 重疊 $\rightarrow$ **FAIL** (Address Collision)<br>$Size > 0 \text{ 且 } Base == 0$ $\rightarrow$ **FAIL** (Unassigned BAR) |

在 PCI Type 00 (Endpoint) 的配置空間中（Offset 0x10 ~ 0x24），暫存器內部**僅存放 Base Address 與屬性 Flag，沒有獨立的 Size / Limit 暫存器**。
為了得知硬體要求多大空間、計算結束位址 $Limit = Base + Size - 1$，並驗證 BIOS 填入的 Base 是否符合「自然對齊」，工具必須透過 PCI 規範定義的標準 Sizing 演算法在極短瞬間量測硬體：
1. **備份** Command 暫存器 (Offset 0x04) 與原 Base。
2. **關閉** Command Register 的 Memory/IO Decode（避免暫時寫入全 1 時硬體誤響應）。
3. **寫入** `0xFFFFFFFF` 至該 BAR。
4. **讀回** Mask，並計算 $Size = \sim(Mask \& \sim FlagMask) + 1$（依 PCI 規範 §6.2.5.1，若為 16-bit I/O 解碼設備，其高 16 位元 hardwired to 0，遮罩以 16-bit 空間反轉計算）。
5. **原值寫回** 原 Base Address（100% 恢復 BIOS 原始配置現場）。
6. **復原** Command 暫存器（重新開啟 Decode）。

> **例外安全 (Exception Safety) 保證**：  
> 探測流程全程受巢狀 `try...finally` 機制保護。即使讀寫暫存器期間發生任何 Python 例外或中斷，原 Base Address 與 Command 暫存器皆保證在 `finally` 區塊強制復原，杜絕暫存器殘留 `0xFFFFFFFF` 或 Decode 永久關閉之風險。
>
> **標準存取模式 (Fixed MCFG / ECAM MMIO)**：  
> 主程式固定採用 ACPI MCFG 表所定義之 ECAM MMIO 實體記憶體映射機制，可無縫支援多 PCI Segment Group 及 PCIe 完整 4KB 配置空間存取。

---

## 三、 CLI 參數規範

```text
Usage: PciBarCheck.py [options]

Options:
  -h, --help            顯示說明訊息並退出
  -m, --map             切換為清單分佈與衝突圖版 (Allocation & Overlap Map 表格) [預設模式]
  -t, --tree            切換為拓撲樹狀階層版 (PCI Topology Tree & BAR Range Hierarchy)
  -s, --segment SEG     指定 PCI Segment Group Number (預設為 0)
  --safe                安全唯讀模式 (不執行暫存器寫入 probe，保留 Base 與 Bridge 靜態分析)
```

> **關於 Safe Mode 的診斷能力說明**：
> 1. PCI Bridge (Type 1 Header) 的 Base、Limit、Size 是暫存器直接提供的硬體唯讀值（Offset 0x1C-0x1D、0x20-0x25、0x28-0x33），不需寫入 probe。
> 2. Endpoint 設備的 Base Address 亦可直接讀取。
> 3. 因此即使在 `--safe` 模式下，**Bridge 視窗衝突、Bridge 跨 4GB、Bridge 巢狀包含，以及設備 Base 落入不相關 Bridge 視窗等已知違規**，依然會精準標記為 **[FAIL]** 並列出 **[FAIL DETAILS]**；只有完全取決於 Endpoint Size 的項目（如自然對齊 `Base % Size`、BAR 與 BAR 疊合）才會標記為 `[SAFE]`。

---

## 四、 模式一：Tree 模式示範輸出 (PCI Topology Tree & Range Hierarchy)

> 執行指令：`python PciBarCheck.py -t` 或 `python PciBarCheck.py --tree`

```text
========================================================================================================
                                  PCI Topology & BAR Range Hierarchy                                     
========================================================================================================
-[0000:00-01]-
  +-00:00.0  Intel Corporation 440FX - 82441FX PMC [8086:1237]
  +-00:01.0  Intel Corporation 82371SB PIIX3 ISA [8086:7000]
  +-00:02.0  Red Hat, Inc. QEMU Virtual Video Controller [1234:1111]
  |   |-- [BAR0] MMIO32    : [0xFD000000 - 0xFDFFFFFF] (16MB) ........................ [PASS]
  |   \-- [BAR2] MMIO32    : [0xFEB00000 - 0xFEB00FFF] (4KB) ......................... [PASS]
  |
  +-00:03.0  Intel Corporation 82540EM Gigabit Ethernet [8086:100E]
  |   |-- [BAR0] MMIO32    : [0xFEBC0000 - 0xFEBDFFFF] (128KB) ....................... [PASS]
  |   \-- [BAR1] I/O       : [0x0000C000 - 0x0000C03F] (64B) ......................... [PASS]
  |
  +-00:04.0-[01-02]-- Red Hat, Inc. QEMU PCI-PCI bridge [1B36:0001]
  |   |
  |   |==== Bridge Windows =============================================================
  |   |  * I/O Window      : [0x0000D000 - 0x0000DFFF] (4KB)
  |   |  * Non-Prefetch MEM: [0xFE000000 - 0xFEFFFFFF] (16MB)
  |   |  * Prefetch MEM64  : [0x0000000800000000 - 0x000000080FFFFFFF] (256MB)
  |   |=================================================================================
  |   |
  |   \--+-01:00.0-[02-02]-- Red Hat, Inc. QEMU PCI-PCI bridge [1B36:0001]
  |      |   |==== Bridge Windows ======================================================
  |      |   |  * Non-Prefetch MEM: [0xFE400000 - 0xFE7FFFFF] (4MB)
  |      |   |==========================================================================
  |      |   |
  |      |   \--+-02:00.0  Red Hat, Inc. QEMU Test Device [1B36:0005]
  |      |      |   \-- [BAR0] MMIO32 : [0xFE400000 - 0xFE43FFFF] (256KB) ............. [PASS]
  |      |      |
  |      |      \--02:01.0  Intel Corporation 82801AA Audio [8086:2415]
  |      |          \-- [BAR0] MMIO32 : [0xFE800000 - 0xFE80FFFF] (64KB) .............. [FAIL]
  |      |                                ^^^ ERROR: Exceeds Bridge 01:00.0 Limit (0xFE7FFFFF)
  |      |
  |      \--01:02.0  Serial Controller [1B36:0002]
  |          \-- [BAR1] I/O    : [0x0000D000 - 0x0000D01F] (32B) ..................... [PASS]
  |
  \-00:05.0  Red Hat, Inc. QEMU USB 3.0 xHCI Controller [1B36:000D]
      \-- [BAR0] MMIO32    : [0xFEBC4000 - 0xFEBD3FFF] (64KB) ........................ [FAIL]
                               ^^^ ERROR: Collision with 00:03.0 BAR0 [0xFEBC4000 - 0xFEBC7FFF]
--------------------------------------------------------------------------------------------------------
[FAIL DETAILS]
1. 02:01.0 BAR0 (MMIO32):
   - Allocated: 0xFE800000 - 0xFE80FFFF
   - Upstream Bridge 01:00.0 Window: 0xFE400000 - 0xFE7FFFFF
   - Result: BAR Base/Limit falls outside the secondary bus bridge window.
2. 00:05.0 BAR0 (MMIO32):
   - Allocated: 0xFEBC4000 - 0xFEBD3FFF
   - Collides with: 00:03.0 BAR0 (0xFEBC0000 - 0xFEBDFFFF)
   - Result: Address overlap in range [0xFEBC4000 - 0xFEBC7FFF].
========================================================================================================
```

## 五、 模式二：Map 模式示範輸出 (預設模式，Allocation & Overlap Map)

> 執行指令：`python PciBarCheck.py` (不加參數預設執行) 或 `python PciBarCheck.py -m`

```text
                    PCI ALLOCATION & OVERLAP MAP TABLE                    

================================================================================
[1] 32-bit MMIO Allocation & Overlap Map
================================================================================
 Range (Base - Limit)        | Size | Claimed By            | Conflict / Note   
-----------------------------+------+-----------------------+-------------------
 0x80000000 - 0x83FFFFFF     | 64MB | Device 00:01.0 BAR0   | PASS
 0x84000000 - 0x87FFFFFF     | 64MB | Device 00:01.0 BAR1   | PASS
 0x89700000 - 0x897FFFFF     |  1MB | Bridge 00:02.0 Window | PASS
   0x89700000 - 0x89700FFF   |  4KB | Device 01:00.0 BAR1   | PASS
 0x89880000 - 0x89883FFF     | 16KB | Device 00:1b.0 BAR0   | PASS
 0x89884000 - 0x89885FFF     |  8KB | Device 00:01.0 BAR2   | PASS
 0x89886000 - 0x89886FFF     |  4KB | Device 00:1f.2 BAR5   | PASS


================================================================================
[2] Above 4GB MMIO Allocation & Overlap Map
================================================================================
 Range (Base - Limit)                | Size | Claimed By        | Conflict
------------------------------------+------+-------------------+------------
 0x0000000800000000 - 0x00000008000FFFFF|  1MB | Brg 00:02.0 Window| PASS
  0x0000000800000000 - 0x0000000800003FFF|  16KB| Dev 01:00.0 BAR4  | PASS
 0x0000000800300000 - 0x00000008003FFFFF|  1MB | Brg 00:02.4 Window| PASS
  0x0000000800300000 - 0x0000000800303FFF|  16KB| Dev 05:00.0 BAR4  | PASS


================================================================================
[3] I/O Port Allocation & Overlap Map
================================================================================
 Range (Base - Limit)        | Size | Claimed By            | Conflict / Note   
-----------------------------+------+-----------------------+-------------------
 0x00006000 - 0x00006FFF     |  4KB | Bridge 00:03.5 Window | PASS
 0x0000E000 - 0x0000EFFF     |  4KB | Bridge 00:02.5 Window | PASS
 0x0000F000 - 0x0000FFFF     |  4KB | Bridge 00:02.4 Window | ! FAIL [1][2][3]
   0x0000F200 - 0x0000F23F   |  64B | Device 00:1f.3 BAR4   | ! [1] Shadowed
   0x0000F240 - 0x0000F25F   |  32B | Device 00:1f.2 BAR4   | ! [2] Shadowed
   0x0000F260 - 0x0000F27F   |  32B | Device 00:01.0 BAR3   | ! [3] Shadowed

================================================================================
[FAIL DETAILS]
1. 00:01.0 BAR3 [0xF260-0xF27F] collides with Peer Bridge 00:02.4 IO Window
   [0xF000-0xFFFF]
2. 00:1f.2 BAR4 [0xF240-0xF25F] collides with Peer Bridge 00:02.4 IO Window
   [0xF000-0xFFFF]
3. 00:1f.3 BAR4 [0xF200-0xF23F] collides with Peer Bridge 00:02.4 IO Window
   [0xF000-0xFFFF]
4. Bridge 00:02.4 IO Window [0xF000-0xFFFF] (Decode Enabled) collides with
   Peer BAR(s): 00:01.0 BAR3, 00:1f.2 BAR4, 00:1f.3 BAR4
================================================================================
```

