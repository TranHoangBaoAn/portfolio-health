# Portfolio Health

Bảng điều khiển kiểm tra "sức khỏe" danh mục cổ phiếu Việt Nam, xây dựng trên dữ liệu SSI API v3.

- **Sinh viên:** K244141598 - Trần Hoàng Bảo Ân
- **Lớp học phần:** 261BFF401101 

> Đây là công cụ phân tích học thuật, **không phải khuyến nghị đầu tư**. Ứng dụng không kết nối tài khoản chứng khoán và không đặt lệnh thật. Danh mục đi kèm (`data_sample/portfolio.csv`) là **danh mục mẫu** với số liệu minh họa.

## 1. Sản phẩm làm gì

- **Vấn đề:** nhà đầu tư cá nhân thường chỉ thấy lãi lỗ từng mã, không biết danh mục tập trung vào đâu, rủi ro hơn thị trường bao nhiêu, hay thiệt hại nếu VN-Index giảm.
- **Người dùng:** nhà đầu tư cá nhân muốn tự rà soát danh mục của mình.
- **Chức năng:**
  - Nhập danh mục (mã, số lượng, giá vốn, tiền mặt) hoặc tải file CSV; thêm, xóa mã.
  - Chỉ số: lãi lỗ, tỷ trọng, độ biến động, Beta, Sharpe, VaR 95%, HHI, tương quan, thanh khoản.
  - 6 quy tắc cảnh báo và xếp loại chung (Tốt, Cần chú ý, Rủi ro cao).
  - Mô phỏng VN-Index giảm 5%, 10%, 20% (và thanh kéo tùy chỉnh).
  - Hiển thị giờ cập nhật dữ liệu và trạng thái dữ liệu thật (số lỗi, phiên thiếu, giá nhảy).
  - Tự cập nhật dữ liệu khi mở ứng dụng (nếu có khóa SSI); tải báo cáo Excel và CSV.
  - Chế độ sáng, tối.

## 2. Kiến trúc và luồng dữ liệu

Luồng dữ liệu, theo thứ tự:

1. **SSI API v3** cung cấp giá ngày, VN-Index, khối ngoại.
2. **collect** tải về và lưu dữ liệu thô vào `data/raw`.
3. **clean** làm sạch, ghi dữ liệu sạch vào `data/clean` và báo cáo chất lượng vào `data/logs`.
4. **analyze** tính chỉ số, cảnh báo, kịch bản.
5. **Giao diện Streamlit** và **báo cáo Excel** hiển thị kết quả cho người dùng.

Các bước kiểm chứng (`tests`, `backtest`, `export_check`) chạy trên dữ liệu sạch và phần phân tích, không nằm trong luồng chính.

| Thành phần | File | Nhiệm vụ |
|---|---|---|
| Khách hàng API | `src/portfolio_health/ssi_client.py` | Lấy token, gọi API, chờ giữa các lần gọi, thử lại khi 429/5xx, ghi nhật ký |
| Thu thập | `collect.py` | Tải giá ngày, VN-Index, khối ngoại; gộp thêm vào dữ liệu cũ, loại trùng |
| Danh sách mã | `universe.py` | Lấy danh sách cổ phiếu HOSE, HNX, UPCoM (masterdata) |
| Làm sạch | `clean.py` | Chuẩn hóa ngày, loại dòng hỏng, tính lợi suất, đánh dấu giá nhảy, kiểm tra phiên thiếu |
| Phân tích | `analyze.py`, `finance/` | Chỉ số, quy tắc cảnh báo, kịch bản giảm |
| Kiểm chứng | `backtest.py`, `export_check.py`, `tests/` | Backtest VaR/Beta, xuất dữ liệu đối chiếu Excel, kiểm thử tự động |
| Báo cáo Excel | `report.py` | Xuất số liệu, diễn giải, cảnh báo, kịch bản |
| Giao diện | `app/streamlit_app.py` | 5 tab: Tổng quan, Quản lý danh mục, Phân tích rủi ro, Mô phỏng thị trường, Phương pháp và dữ liệu |

Dữ liệu lưu bằng file CSV (theo ngày, khối lượng nhỏ, dễ truy vết và chạy lại), không dùng cơ sở dữ liệu.

## 3. Cài đặt

Yêu cầu: Python 3.10 trở lên.

```
python -m venv .venv
.venv\Scripts\activate            # Windows (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
pip install -e .
```

## 4. Cấu hình khóa API

Khóa SSI chỉ cần khi **tải dữ liệu mới**. Chạy ứng dụng với dữ liệu mẫu có sẵn thì không cần khóa.

1. Sao chép `.env.example` thành `.env` (Windows: `copy .env.example .env`; Mac/Linux: `cp .env.example .env`).
2. Điền giá trị thật vào `.env`:
   ```
   SSI_CONSUMER_ID=...
   SSI_CONSUMER_SECRET=...
   ```
3. **Không commit và không chia sẻ file `.env`.** File này đã nằm trong `.gitignore`.

## 5. Chạy ứng dụng

```
streamlit run app/streamlit_app.py
```

Ứng dụng đọc dữ liệu sạch ở `data/clean`; nếu chưa có, nó dùng bản chụp trong `data_sample/` kèm bài nộp (khi đó giao diện ghi rõ đang dùng bản chụp).
Khi mở ứng dụng, nếu có khóa `.env` và dữ liệu cũ hơn phiên giao dịch gần nhất, ứng dụng tự cập nhật các mã trong danh mục và VN-Index (có chốt chặn 30 phút). Không có khóa thì bước này bị bỏ qua.

## 6. Cập nhật dữ liệu thủ công

Dữ liệu ngày chỉ đầy đủ sau phiên đóng cửa (khoảng 15h).

```
python -m portfolio_health.check_ssi --symbol FPT      # thử kết nối SSI
python -m portfolio_health.universe                    # danh sách toàn bộ mã (cần khi dùng --all)
python -m portfolio_health.collect --symbols FPT HPG VCB MWG VNM    # các mã trong danh mục
python -m portfolio_health.collect --all               # toàn bộ cổ phiếu
python -m portfolio_health.clean                       # làm sạch
python -m portfolio_health.clean --export-sample       # xuất bản chụp vào data_sample/ để nộp kèm
```

Quy định gọi API: chờ 0,25 giây giữa các lần gọi (khoảng 4 lần/giây, dưới giới hạn của SSI và NEO), thử lại có chờ tăng dần khi gặp 429 hoặc lỗi 5xx.

## 7. Kiểm thử và kiểm chứng

```
python -m pytest                                              # toàn bộ kiểm thử tự động
python -m pytest tests/test_edge_cases.py -v                  # riêng nhóm trường hợp biên
python -m portfolio_health.backtest                           # backtest VaR 95% và Beta (cửa sổ 60 và 120 phiên)
python -m portfolio_health.export_check --symbol FPT --sessions 60   # xuất dữ liệu để đối chiếu Excel
python -m portfolio_health.analyze                            # in chỉ số của danh mục mẫu ra màn hình
```

- `export_check` ghi `data/check/check_FPT.csv` và in ba số của chương trình (lợi suất ngày trung bình, biến động năm, Beta). Tính lại bằng Excel: `=AVERAGE(...)`, `=STDEV.S(...)*SQRT(250)`, `=SLOPE(...)` rồi so sánh.
- `backtest` lưu kết quả vào `data/backtest/`.
- `tests/test_edge_cases.py` kiểm tra các trường hợp biên: tiền mặt âm hoặc không hữu hạn, chia cho 0 (Beta, Sharpe), VaR không âm, thiếu dữ liệu thanh khoản hoặc Beta (hiện "Chưa đủ dữ liệu" chứ không báo "Ổn"), giá của một mã cũ hơn ngày dữ liệu chung, trạng thái trong báo cáo Excel.

## 8. Cấu trúc thư mục

```
app/                  giao diện Streamlit
src/portfolio_health/ mã nguồn (collect, clean, analyze, finance/, backtest, ...)
tests/                kiểm thử tự động
data_sample/          danh mục mẫu và bản chụp dữ liệu sạch kèm bài nộp
data/raw, clean, logs, check, backtest   tạo khi chạy (không đưa vào kho mã)
.streamlit/config.toml  cấu hình giao diện sáng/tối
.env.example          mẫu cấu hình khóa API
```

## 9. Cấu trúc dữ liệu

Danh mục nhập vào (CSV, ba cột bắt buộc): `symbol`, `quantity`, `cost_price`. Dòng `CASH` (số lượng 1, giá vốn = số tiền) biểu diễn tiền mặt.

Dữ liệu sạch trong `data/clean/`:

| File | Cột chính |
|---|---|
| `prices.csv` | `symbol`, `date`, `open`, `high`, `low`, `close`, `volume`, `value`, `foreign_buy_*`, `foreign_sell_*`, `foreign_net_value`, `prev_close`, `ret`, `jump_flag`, `fetched_at` |
| `index.csv` | `date`, `index_code`, `open`, `high`, `low`, `close`, `ret`, `volume`, `fetched_at` |
| `universe.csv` | `symbol`, `board`, `ref_price`, `ceiling`, `floor`, `trading_date` |

Báo cáo chất lượng dữ liệu và nhật ký tải nằm trong `data/logs/`. Múi giờ dùng thống nhất là Asia/Ho_Chi_Minh.

## 10. Phương pháp tài chính (tóm tắt)

- Lợi suất ngày đơn giản; lợi suất danh mục = tổng (tỷ trọng × lợi suất), tỷ trọng theo tổng tài sản, tiền mặt có lợi suất 0.
- Độ biến động năm = độ lệch chuẩn (ddof=1) × √250. Beta = Cov(r_danh mục, r_VN-Index) / Var(r_VN-Index).
- Sharpe với lãi suất phi rủi ro giả định 4,5%/năm. VaR 95% lịch sử 1 ngày.
- HHI tính trên phần cổ phiếu (chuẩn hóa), số cổ phiếu hiệu dụng = 1/HHI.
- Kịch bản giảm: ΔV = tổng tài sản × Beta danh mục × mức giảm VN-Index (ước lượng tuyến tính).

Ngưỡng cảnh báo mặc định (người dùng chỉnh được ở thanh tham số): một mã > 40% tổng tài sản; Beta > 1,2; biến động danh mục > biến động VN-Index; tiền mặt < 5%; tương quan hai mã > 0,8; vị thế > 5% giá trị giao dịch bình quân 20 phiên. Các ngưỡng là quy ước thực hành, không phải quy định pháp luật. Xếp loại chung đếm số quy tắc bị kích hoạt: 0 là Tốt, 1–2 là Cần chú ý, từ 3 là Rủi ro cao.
Chi tiết công thức, cơ sở ngưỡng và kết quả backtest xem trong báo cáo.

## 11. Giới hạn đã biết

- Dữ liệu theo ngày, không phải thời gian thực. Chỉ cổ phiếu 3 ký tự trên HOSE, HNX, UPCoM (không gồm ETF, chứng quyền, phái sinh).
- Mã mới niêm yết có dưới 60 phiên chung với VN-Index bị từ chối.
- Khi giá của một mã cũ hơn ngày dữ liệu chung, hoặc thiếu dữ liệu để đánh giá một quy tắc, giao diện hiện dòng "Lưu ý dữ liệu" và không kết luận "ổn".
- Tài liệu SSI mô tả endpoint nến ngày (GetDailyOHLC) nhưng không nêu giá có được điều chỉnh cổ tức, chia tách hay không, và không nêu đơn vị. Dữ liệu FPT thu về có nhiều số lẻ ở giai đoạn đầu, gợi ý giá lịch sử có thể đã điều chỉnh; điểm này chưa được xác nhận nên lợi suất quanh ngày chia cổ tức cần được đọc thận trọng.
- Giá trị giao dịch `value` từ SSI khớp khối lượng × giá đóng cửa (kiểm tra 228.961 dòng, tỷ lệ 1,0), nên là số ước tính, không phải giá trị khớp lệnh thật; tỷ lệ thanh khoản cũng là ước tính. Đơn vị giá và giá trị là đồng.
- Mô hình giữ tỷ trọng hiện tại cố định; Beta tuyến tính nên kịch bản giảm có thể thấp hơn thiệt hại thực khi thị trường giảm mạnh; VaR lịch sử nhiễu với mẫu ngắn.
- Backtest dùng cửa sổ 60 và 120 phiên, còn ứng dụng dùng toàn bộ phiên có sẵn; chưa có kiểm định dồn cụm cho các lần vượt VaR.
- Danh mục mẫu chỉ có 5 mã và số liệu minh họa.

## 12. Bảo mật và sử dụng có trách nhiệm

- Khóa API chỉ nằm trong `.env`, không đưa lên kho mã, báo cáo hay video. Nếu lỡ lộ khóa, thu hồi và đổi ngay.
- Ứng dụng không đặt lệnh thật, không lưu thông tin tài khoản. Danh mục người dùng nhập chỉ dùng trong phiên chạy.
- Không dùng kết quả làm căn cứ mua bán; đây là công cụ học thuật.

## 13. Nguồn dữ liệu

SSI API v3 (https://developers.ssi.com.vn/). Dữ liệu được dùng cho mục đích học tập trong phạm vi đồ án.