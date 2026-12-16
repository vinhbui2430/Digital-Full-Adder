# Dự án Mô phỏng & Kiểm chứng LTspice — Thiết kế VLSI (Nhóm 5, HUST HK 2026.1)

Bộ mã nguồn SPICE (`.cir`, `.lib`) và sơ đồ nguyên lý phân cấp LTspice (`.asc`, `.asy`) hoàn chỉnh dùng để mô phỏng, đối chiếu và bảo vệ trực tiếp trên máy tính cá nhân cho đề tài cuối kỳ học phần **Thiết kế VLSI** (GVHD: **TS. Võ Lê Cường**):
- **Phần 1 (35%):** Bộ cộng toàn phần 1-bit **Mirror Full Adder 28T (`FA28`)** và mạch đối chứng **34T (`FA34`)**.
- **Phần 2 (50%):** Bộ nhân mảng 4×4 không dấu **Conventional Array Multiplier (`MUL4`, 376T)**.
- **Phần 3A (15%):** Bộ nhân 4×4 có dấu bù 2 **Modified Baugh–Wooley (`MUL4S`, 380T — chỉ +4T)**.

> **Thành viên Nhóm 5:** Nguyễn Đức Phúc (20234032) · Trần Trung Hiếu (20234010) · Bùi Đức Công Vinh (20210969)  
> **Tiến trình mô phỏng:** TSMC 180 nm (MOSIS Lot `T58F`, BSIM3v3.1 `LEVEL=49`), góc Typical (`TT`), $T = 27^\circ\text{C}$, $V_{DD} = 1{,}8\text{ V}$, ngõ vào lái bằng `INV4X`, ngõ ra tải chuẩn `FO4` (`LOAD4`).

---

## 1. Cấu trúc cây thư mục và chức năng từng tệp

```text
C:\Users\ADMIN\Desktop\code\FA\
├── README.md                          # Tài liệu hướng dẫn tổng quan, thuật toán, số liệu & demo
├── models\
│   └── tsmc180.lib                    # Mô hình MOSFET MOSIS T58F BSIM3v3.1 (CMOSN & CMOSP, TNOM=27°C)
├── sim\                               # Bộ netlist SPICE (.cir) kiểm chứng toàn diện & tự động hóa
│   ├── cells.lib                      # Thư viện 13 subcircuit gốc (INV..FA28, FA34, MUL4, MUL4S)
│   ├── generate_testbenches.py        # Script Python sinh 10 testbench .cir + cấu hình sóng .plt
│   ├── verify_all_ltspice.py          # Chạy batch LTspice.exe -b, giải mã .raw/.log, xuất bảng đối chiếu
│   ├── stimulus_meta.json             # Lưu chuỗi vector Euler 57 & hoán vị ngẫu nhiên 256 (seed=2026)
│   ├── 01_fo4_tb.cir (+ .plt)         # Mạch 3 tầng định hình sườn đo chuẩn đơn vị 1 FO4 (~104,5 ps)
│   ├── 02_cells_char_tb.cir           # Đặc tính hóa trễ cung của AND2, HA14, NAND2 (driver INV4X, tải FO4)
│   ├── 03_fa28_vs_fa34_euler57_tb.cir (+ .plt) # Chu trình Euler 57 vector (56 chuyển trạng thái) FA28 vs FA34
│   ├── 04_mul4_256_rand_tb.cir        # Kiểm chứng 256/256 tổ hợp ngẫu nhiên (250 MHz) & P_dyn của MUL4
│   ├── 05_mul4_crit_tb.cir (+ .plt)   # 6 cặp đường găng chậm nhất của MUL4 (đỉnh 0×0 → 11×11 @ P6)
│   ├── 06_mul4s_256_rand_tb.cir       # Kiểm chứng 256/256 có dấu (6 điểm biên đầu + 250 ngẫu nhiên)
│   ├── 07_mul4s_crit_tb.cir (+ .plt)  # 6 cặp đường găng chậm nhất của MUL4S (đỉnh 3×3 → 2×(-1) @ P6)
│   ├── 08_leakage_dc_tb.cir           # Đo công suất tĩnh DC (.op + .step) trên 5 trạng thái MUL4 & MUL4S
│   ├── 09_mul4_counter256_tb.cir      # Kiểm chứng chéo bộ đếm 256 vector cho MUL4 (Chương 6)
│   ├── 10_mul4s_counter256_tb.cir     # Kiểm chứng chéo bộ đếm 256 vector cho MUL4S (Chương 6)
│   ├── ltspice_results.json           # Toàn bộ số liệu trích xuất tự động từ LTspice (.raw/.log)
│   └── verification_report.md         # Bảng đối chiếu tự động LTspice thực đo vs Báo cáo LaTeX
└── ltspice\                           # Bộ sơ đồ nguyên lý phân cấp LTspice GUI (.asc + .asy) độc lập
    ├── tsmc180.lib                    # Bản sao mô hình giúp mở trực tiếp mọi .asc không cần sửa đường dẫn
    ├── make_schematics.py             # Sinh 13 cell phân cấp (.asc/.asy) & 4 GUI testbench (dùng nmos4/pmos4)
    ├── verify_schematics.py           # Chạy batch LTspice.exe -b trực tiếp trên 4 tệp *_tb.asc & kiểm tra 100%
    ├── schematic_verification.json    # Kết quả kiểm chứng 4 schematic testbench (.asc)
    ├── INV.{asc,asy}, INV2.{asc,asy}, INV4X.{asc,asy}, LOAD4.{asc,asy}
    ├── NAND2.{asc,asy}, NOR2.{asc,asy}, AND2.{asc,asy}, OR2.{asc,asy}, HA14.{asc,asy}
    ├── FA28.{asc,asy}, FA34.{asc,asy}, MUL4.{asc,asy}, MUL4S.{asc,asy}
    ├── FO4_tb.asc (+ .plt)            # GUI Testbench đo 1 FO4 (mở bấm Run → Ctrl+L xem kết quả)
    ├── FA28_tb.asc (+ .plt)           # GUI Testbench 16 vector (phủ đủ 8/8 trạng thái FA28)
    ├── MUL4_tb.asc (+ .plt)           # GUI Testbench bộ đếm 256 tổ hợp cho MUL4 (376T)
    └── MUL4S_tb.asc (+ .plt)          # GUI Testbench bộ đếm 256 tổ hợp có dấu cho MUL4S (380T)
```

---

## 2. Mô tả thuật toán và kiến trúc thiết kế

### 2.1. Quy chuẩn Testbench & Định cỡ transistor cơ bản
- **Inverter tham chiếu (`INV`):** $L = 180\text{ nm}$, $W_n = 0{,}36\ \mu\text{m}$, $W_p = 1{,}50\ \mu\text{m}$ ($W_p / W_n \approx 4{,}17$ để bù độ linh động lỗ trống $\mu_p < \mu_n$ của lô MOSIS T58F và đạt $V_M \approx 0{,}90\text{ V}$).
- **Driver & Tải chuẩn:** Mọi ngõ vào đi qua `INV4X` ($W_n/W_p = 1{,}44/6{,}0\ \mu\text{m}$); mọi ngõ ra lái tải `LOAD4` ($4 \times \text{INV}$). Nguồn cấp được tách thành `VTB` (cho driver/load) và `VDD1` (riêng cho DUT) để đo chính xác $P_{\mathrm{dyn}} = -\mathrm{avg}\big(V(\text{vdd1})\cdot I(\text{VDD1})\big)$.
- **Định nghĩa 1 FO4:** Chuỗi 3 tầng inverter tham chiếu mang tải FO4 (`X1` $\to$ `X2` $\to$ `XD` $\to$ `LOAD4`); đo độ trễ trung bình $(t_{pHL} + t_{pLH})/2$ tại tầng thứ 3 (`n2 → n3`).

### 2.2. Phần 1 — Full Adder 1-bit Mirror Adder 28T (`FA28`)
- Khai thác **tính chất tự đối ngẫu (self-dual)** của hàm nhớ đa số và hàm tổng:
  $$\overline{C_o} = \overline{AB + C_i(A+B)} \quad (10\text{T}), \qquad \overline{S} = \overline{ABC_i + \overline{C_o}(A+B+C_i)} \quad (14\text{T}),$$
  kết hợp 2 inverter đệm cỡ $2\times$ (`INV2`, 4T) tạo ra tổng cộng **28 transistor** (giảm 6T so với `FA34` = `2×HA14 + OR2`).
- **Cấu trúc ảnh gương (Mirror — *not dual* PUN/PDN):** PUN và PDN có cùng đồ thị kết nối, tối đa **2T nối tiếp** trên đường Carry và **đặt chân $C_i$ sát nút $\overline{C_o}$** (giúp cung $C_i \to C_o$ nhanh nhất chỉ $\approx 185\text{ ps} = 1{,}77\text{ FO4}$).
- **Định cỡ theo độ sâu chuỗi $W \times k$:** nhánh 2T & `INV2` dùng $0{,}72 / 3{,}00\ \mu\text{m}$; nhánh 3T khối Sum dùng $1{,}08 / 4{,}50\ \mu\text{m}$.
- **Kiểm chứng động đầy đủ (57 vector / 56 chuyển trạng thái):** Dùng thuật toán Hierholzer tìm chu trình Euler trên đồ thị có hướng đầy đủ $K_8$, đi qua đủ mọi cặp chuyển trạng thái có thứ tự $(A,B,C_i)_{\text{cũ}} \to (A,B,C_i)_{\text{mới}}$ tại $f = 500\text{ MHz}$ ($T = 2\text{ ns}$).

### 2.3. Phần 2 — Bộ nhân mảng 4×4 không dấu (`MUL4`, 376T)
- Kiến trúc mảng truyền thống gồm **16 `AND2`** (96T) + **4 `HA14`** (56T) + **8 `FA28`** (224T) = **376 transistor**.
- Mọi bit nhớ lan truyền ngang (ripple carry) đều được đấu vào chân **$C_i$ nhanh nhất** của `FA28`.
- **Chiến lược kiểm chứng:**
  1. Quét đầy đủ **256/256 tổ hợp** ngẫu nhiên (`seed=2026`, $T = 4\text{ ns}$, $250\text{ MHz}$) để đo công suất động thực tế và xác nhận full-swing.
  2. Kiểm chứng **6 cặp đường găng worst-case** đã sàng lọc từ toàn bộ 65.280 cặp chuyển trạng thái, trong đó cặp chậm nhất là $(0,0) \to (11,11)$ tại $P_6$ (độ sâu 20 tầng).

### 2.4. Phần 3A — Bộ nhân 4×4 có dấu Baugh–Wooley sửa đổi (`MUL4S`, 380T)
- Với hai số bù 2 4-bit $A, B \in [-8, 7]$, áp dụng đồng nhất thức chính xác $-x = \overline{x} - 1$ để khử toàn bộ 6 tích riêng phần mang dấu âm ($a_i b_3, a_3 b_j$ với $i, j \in \{0,1,2\}$):
  $$P = \sum_{i=0}^{2}\sum_{j=0}^{2} a_i b_j 2^{i+j} + a_3 b_3 2^6 + \sum_{i=0}^{2}\overline{a_i b_3}\,2^{i+3} + \sum_{j=0}^{2}\overline{a_3 b_j}\,2^{j+3} + 2^4 + 2^7 \pmod{2^8}.$$
- **Chỉ 3 điểm sửa đổi phần cứng so với `MUL4` (tổng `+4T`):**
  1. Đổi 6 cổng `AND2` (6T) tại các tích âm thành **6 cổng `NAND2` (4T)** $\Rightarrow -12\text{T}$.
  2. Nâng `XH13` (`HA14`, 14T) ở cột $2^4$ thành **`XF13` (`FA28`, 28T)** với chân **`B = vdd`** (hằng `'1'`) và **`Ci = c12`** $\Rightarrow +14\text{T}$.
  3. Thêm 1 inverter **`XI7` (`INV` 1×, 2T)** đảo `c33` tạo $P_7$ (cộng $+2^7 \pmod{2^8}$) $\Rightarrow +2\text{T}$.
- Tổng tài nguyên: $376 - 12 + 14 + 2 = \mathbf{380\text{ transistor}}$ ($+1{,}1\%$).

---

## 3. Bảng tổng hợp số liệu kiểm chứng thực đo trên LTspice

Toàn bộ các số liệu dưới đây đã được chạy kiểm chứng trực tiếp bằng `LTspice.exe -b` trên máy hiện tại (`.options plotwinsize=0`, `TT`, $27^\circ\text{C}$, $V_{DD}=1{,}8\text{ V}$) và đối chiếu với báo cáo `main.pdf`:

### 3.1. Đối chiếu toàn hệ thống (`.cir` & `.asc` vs Báo cáo `main.pdf`)

| Hạng mục kiểm chứng | Báo cáo (`main.pdf`) | Thực đo LTspice (`.cir`) | Schematic LTspice (`.asc`) | Kết quả |
|---|---|---|---|---|
| **1 FO4** (`t_pHL` / `t_pLH`) | **104,6 ps** (LTspice 104,5) | **104,46 ps** (103,6 / 105,3) | **104,46 ps** | **Khớp < 0,05%** |
| **FA28** chức năng | 57/57 (Euler) · 16/16 (GUI) | **57/57** (`V_OL=0 mV`, `1,8 V`) | **16/16** (`53,5 µW`) | **PASS** |
| **FA28** `P_avg` / `E_op` (500 MHz) | 60,1 µW / 120,1 fJ | **58,26 µW / 116,5 fJ** | — | **PASS** |
| **FA28** `tp_max(S)` / `Ci → Co` | 316 ps / 184 ps | **308,0 ps / 185,0 ps** | — | **Khớp** |
| **FA28 vs FA34** (`P_avg` / `PDP`) | 60,1 vs 94,1 µW · 19,0 vs 39,2 fJ | **58,26 vs 93,8 µW · 17,9 vs 40,6 fJ** | — | **FA28 thắng toàn diện** |
| **MUL4** chức năng 256/256 | 256/256 | **256/256** (`0,063 mV / 1,800 V`) | **256/256** (counter) | **PASS** |
| **MUL4** Worst-case (`0×0→11×11`) | **1 965 ps** (18,8 FO4 ≤ 25) | **1 940,8 ps** (**18,58 FO4** ≤ 25) | — | **ĐẠT Spec (dư 25%)** |
| **MUL4** Slew 10–90% max | 219 ps (2,1 FO4 ≤ 4) | **232,8 ps** (**2,23 FO4** ≤ 4) | — | **ĐẠT Spec (dư 44%)** |
| **MUL4** `P_dyn` / `E_op` / `PDP` | 404,6 µW / 1,62 pJ / 0,795 pJ | **403,5 µW / 1,61 pJ / 0,783 pJ** | — | **Khớp < 0,3%** |
| **MUL4S** chức năng 256/256 có dấu | 256/256 (`(-8)×(-8)=+64`) | **256/256** (6 biên + 250 rand) | **256/256** (counter) | **PASS** |
| **MUL4S** Worst-case (`3×3→2×(-1)`) | **2 013 ps** (19,24 FO4) | **2 012,4 ps** (**19,26 FO4** @ `P6`) | — | **Khớp 0,03%** |
| **MUL4S** `P_dyn` / `E_op` / `PDP` | 542,9 µW / 2,17 pJ / 1,093 pJ | **534,3 µW / 2,14 pJ / 1,075 pJ** | — | **Khớp ~1,5%** |
| **Leakage DC TB** (`MUL4` / `MUL4S`) | 3,70 nW / 3,72 nW (ngspice) | **2,57 nW / 2,62 nW** (LTspice `.op`) | — | **Nhỏ hơn $P_{\mathrm{dyn}}$ $10^5$ lần** |
| **Counter 256** `MUL4` (`P` / `tp`) | 209,6 µW / 1 595 ps | **209,0 µW / 1 596,8 ps** | **214,2 µW / 1 596,8 ps** | **Khớp < 0,2% trễ** |
| **Counter 256** `MUL4S` (`P` / `tp`) | 266,5 µW / 1 660 ps | **265,9 µW / 1 662,0 ps** | **273,6 µW / 1 717,0 ps** | **Khớp** |

> *Ghi chú kỹ thuật:* Sai lệch nhỏ ở bài đo công suất tĩnh DC (`2,57 nW` trên LTspice so với `3,70 nW` trên ngspice) xuất phát từ khác biệt xử lý điện dẫn rò hội tụ `GMIN` mặc định giữa hai bộ giải SPICE; cả hai đều xác nhận rò tĩnh chỉ ở mức vài nano-watt ($\approx 10^{-5} \times P_{\mathrm{dyn}}$).

---

## 4. Hướng dẫn cài đặt và triển khai trên máy tính cá nhân

### 4.1. Cài đặt phần mềm (5 phút)
1. **Cài đặt LTspice (bắt buộc):** Tải bản miễn phí chính thức tại [analog.com/ltspice](https://www.analog.com/en/resources/design-tools-and-calculators/ltspice-simulator.html) và cài vào đường dẫn mặc định `C:\Program Files\ADI\LTspice\LTspice.exe`.
2. **Cài đặt Python 3.10+ & `numpy` (chỉ cần nếu muốn chạy script kiểm chứng tự động hàng loạt):**
   ```powershell
   pip install numpy
   ```
3. **Sao chép dự án sang máy cá nhân:** Chỉ cần copy nguyên thư mục `FA\` sang bất kỳ vị trí nào trên máy (ví dụ `D:\VLSI\FA\`). Toàn bộ đường dẫn trong `.cir` và `.asc` đều dùng **đường dẫn tương đối** và sử dụng ký hiệu `nmos4`/`pmos4`/`voltage` có sẵn của LTspice nên **chạy ngay không cần cấu hình thêm thư viện ngoài**.

### 4.2. Chạy và xem dạng sóng trực tiếp trên giao diện LTspice GUI (Dùng khi bảo vệ)
- **Cách 1 — Mở sơ đồ nguyên lý phân cấp (trực quan khối mạch, bấm đúp vào khối để chui vào bên trong):**
  1. Mở thư mục `ltspice\`.
  2. Nhấp đúp mở lần lượt `FO4_tb.asc`, `FA28_tb.asc`, `MUL4_tb.asc`, `MUL4S_tb.asc` (hoặc mở riêng `FA28.asc`, `MUL4.asc`, `MUL4S.asc` để trình bày kích thước transistor & 3 điểm sửa Baugh–Wooley).
  3. Bấm nút **Run** (hình người chạy) — LTspice sẽ tự động mở các cửa sổ dạng sóng đã thiết lập sẵn trong tệp `.plt`.
  4. Nhấn **`Ctrl + L`** để mở *SPICE Error Log* xem ngay kết quả `.meas` (`fo4 = 1.04459e-10`, `p_avg_fa28`, `p_avg_counter`).
- **Cách 2 — Mở các bài đo chuyên sâu (đường găng & đối chứng `FA28` vs `FA34`):**
  1. Trong LTspice, chọn **File → Open**, đổi bộ lọc đuôi tệp sang **Netlists (`*.cir`)** trong thư mục `sim\`.
  2. Mở `01_fo4_tb.cir`, `03_fa28_vs_fa34_euler57_tb.cir`, `05_mul4_crit_tb.cir`, `06_mul4s_256_rand_tb.cir` (kiểm tra điểm biên `(-8)×(-8) = +64` ngay tại `t = 0..4 ns`: `P6 = 1,8 V`, các bit khác `0 V`), hoặc `07_mul4s_crit_tb.cir`.
  3. Bấm **Run** và nhấn **`Ctrl + L`** để xem trực tiếp kết quả `.meas`.

### 4.3. Chạy kiểm chứng tự động toàn bộ bằng dòng lệnh (Batch Verification)
Mở PowerShell tại thư mục `FA\`:
```powershell
# 1. (Tùy chọn) Sinh lại toàn bộ 10 tệp .cir và .plt từ script
python sim\generate_testbenches.py

# 2. Chạy toàn bộ 10 testbench .cir trên LTspice (mất ~2 phút; thêm --reuse để phân tích lại trong 2 giây)
python sim\verify_all_ltspice.py
python sim\verify_all_ltspice.py --reuse

# 3. Chạy kiểm chứng toàn bộ 4 schematic phân cấp .asc (FO4_tb, FA28_tb, MUL4_tb, MUL4S_tb)
python ltspice\verify_schematics.py
```

### 4.4. Phân công công việc & Kịch bản Demo bảo vệ (đồng bộ Báo cáo & Slide 03)

| Thành viên & MSSV | Vai trò & Nhiệm vụ chính | Kịch bản Demo trực tiếp trên LTspice |
|---|---|---|
| **Nguyễn Đức Phúc** (`20234032`, *Trưởng nhóm*) | Testbench theo đề & đo FO4; Phần 2 (`MUL4`, đường găng, bảng Spec, tính tay STA/Rabaey); Phần 3A (`Baugh–Wooley`, `MUL4S`); kiểm chứng chéo LTspice ↔ ngspice & tổng hợp báo cáo | Mở `ltspice\FO4_tb.asc` (`Ctrl+L` → `104,46 ps`); mở `ltspice\MUL4.asc` / `MUL4S.asc` chỉ 376T → 380T (`+4T`); mở `sim\05_mul4_crit_tb.cir` (`0×0 → 11×11`: `1 940,8 ps`), `sim\06_mul4s_256_rand_tb.cir` (`(-8)×(-8) = +64` tại `t = 0–4 ns`) và `sim\07_mul4s_crit_tb.cir` (`3×3 → 2×(-1)`: `2 012,4 ps`) |
| **Trần Trung Hiếu** (`20234010`) | BTL giữa kỳ; Phần 1: tối ưu Boolean, chọn Mirror Adder `FA28`, tính kích thước transistor, vẽ schematic `FA28` & so sánh `FA28` với `FA34` | Mở `ltspice\FA28.asc`, `AND2.asc`, `HA14.asc` chỉ rõ kích thước từng nhánh (`0,72/3,00 µm`, `1,08/4,50 µm`, `INV2`) và vị trí chân `Ci` đặt sát nút `cob`; giải trình cơ sở tự đối ngẫu từ ECE 4740 Lecture 20 & Weste Hình 11.4 |
| **Bùi Đức Công Vinh** (`20210969`) | Phần 1: đồ thị Euler & Stick Diagram `FA28`; mô phỏng FA 56 chuyển trạng thái (trễ từng cung, công suất, PDP, glitch); vẽ hình draw.io & hoàn thiện slide | Mở `ltspice\FA28_tb.asc` chạy dạng sóng 8/8 tổ hợp và mở `sim\03_fa28_vs_fa34_euler57_tb.cir` so sánh trực tiếp xung glitch trên `V(s34)` so với `V(s28)` sạch và mức giảm công suất/PDP (`58,3 µW` vs `93,8 µW`) |
