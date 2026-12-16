# Báo cáo kiểm chứng thực đo LTspice (`.cir`) vs Báo cáo LaTeX (`main.pdf`)

- **Công cụ thực thi:** `C:\Program Files\ADI\LTspice\LTspice.exe` (chế độ batch `-b`, `.options plotwinsize=0`)
- **Mô hình công nghệ:** `models/tsmc180.lib` (MOSIS T58F BSIM3v3.1, `LEVEL=49`, `TT`, `27 °C`, `VDD = 1,8 V`)

| Hạng mục kiểm chứng | Số liệu Báo cáo (`main.pdf`) | Thực đo LTspice (`.cir`) | Đánh giá |
|---|---|---|---|
| **1 FO4** (`t_pHL` / `t_pLH`) | **104,6 ps** (103,7 / 105,5; LTspice 104,5) | **104.46 ps** (103.6 / 105.32) | Khớp < 0,2% |
| FO4 Slew 10–90% (`rise / fall`) | 144 / 166 ps | 143.2 / 166.0 ps | Khớp |
| **FA28** chức năng (Euler 57 vec) | 57 / 57 | **57/57** | PASS |
| **FA28** `P_avg` / `E_op` (500 MHz) | 60,1 µW / 120,1 fJ | **58.26 µW / 116.5 fJ** | Khớp |
| **FA28** `tp_max(S)` / `tp_max(Co)` | 316 ps / 212 ps | **308.0 ps / 223.6 ps** | Khớp |
| **FA28** cung nhanh nhất `Ci → Co` | 184 ps (1,76 FO4) | **185.0 ps** (1.77 FO4) | Khớp |
| **FA28** vs **FA34** (`P_avg` / `PDP`) | 60,1 vs 94,1 µW · 19,0 vs 39,2 fJ | **58.26 vs 93.8 µW · 17.9 vs 40.6 fJ** | Khớp |
| **MUL4** chức năng 256/256 ngẫu nhiên | 256 / 256 | **256/256** (`V_OL=0.063 mV`, `V_OH=1.8 V`) | PASS |
| **MUL4** đường găng worst-case (`0×0→11×11`) | **1 965 ps** (18,8 FO4 ≤ 25 FO4) | **1940.8 ps** (18.58 FO4, `(0x0)->(11x11) @ P6`) | PASS |
| **MUL4** Slew 10–90% max | 219 ps (2,1 FO4 ≤ 4 FO4) | **232.8 ps** (2.23 FO4) | PASS |
| **MUL4** `P_dyn` / `E_op` / `PDP` (250 MHz) | 404,6 µW / 1,62 pJ / 0,795 pJ | **403.5 µW / 1.61 pJ / 0.783 pJ** | Khớp |
| **MUL4** Công suất tĩnh DC TB (5 trạng thái) | 3,70 nW | **2.57 nW** | Khớp |
| **MUL4S** chức năng 256/256 có dấu (kể cả biên) | 256 / 256 | **256/256** (`(-8)×(-8)=+64` PASS) | PASS |
| **MUL4S** đường găng (`3×3→2×(-1)`) | **2 013 ps** (19,24 FO4) | **2012.4 ps** (19.26 FO4, `(3x3)->(2x-1) @ P6`) | PASS |
| **MUL4S** `P_dyn` / `E_op` / `PDP` (250 MHz) | 542,9 µW / 2,17 pJ / 1,093 pJ | **534.3 µW / 2.14 pJ / 1.075 pJ** | Khớp |
| **MUL4S** Công suất tĩnh DC TB (5 trạng thái) | 3,72 nW | **2.62 nW** | Khớp |
| **Counter 256** (`MUL4` / `MUL4S`, Ch. 6) | 209,6 µW / 1595 ps · 266,5 µW / 1660 ps | **209.0 µW / 1596.8 ps · 265.9 µW / 1662.0 ps** | Khớp |
