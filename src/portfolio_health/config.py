"""Hằng số và cấu hình dùng chung. Mọi ngưỡng, đường dẫn, tên trường chỉ khai báo ở đây."""

from pathlib import Path

# --- Múi giờ ---------------------------------------------------------------
TZ_NAME = "Asia/Ho_Chi_Minh"  # UTC+7, không có giờ mùa hè

# --- SSI API v3 (api.ssi.com.vn) -------------------------------------------
BASE_URL = "https://api.ssi.com.vn"
EP_TOKEN = "/api/v3/auth/token"
EP_OHLC = "/api/v3/data/ohlc"
EP_SECURITIES_SUMMARY = "/api/v3/data/securitiesSummary"
EP_INDEX_SUMMARY = "/api/v3/data/indexSummary"
EP_INDEX_LIST = "/api/v3/data/indexList"
EP_MASTER_DATA = "/api/v3/data/masterdata"
EP_CORPORATE_ACTIONS = "/api/v3/data/corporateActions"

SSI_DATE_FORMAT = "%Y/%m/%d"  # SSI v3: YYYY/MM/DD
PAGE_SIZE = 1000

# Gọi chậm và thận trọng (SDK chính thức mặc định tối đa 10 yêu cầu/giây).
MIN_REQUEST_INTERVAL_SEC = 0.25
MAX_RETRIES = 3
BACKOFF_BASE_SEC = 1.5
REQUEST_TIMEOUT_SEC = 20

# --- Đường dẫn -------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CLEAN_DIR = DATA_DIR / "clean"
LOG_DIR = DATA_DIR / "logs"

# --- Trường dự kiến (tên theo SDK chính thức; xác nhận thật bằng check_ssi) --
EXPECTED_STOCK_FIELDS = [  # endpoint securitiesSummary
    "tradingDate",
    "close",
    "refPrice",
    "ceiling",
    "floor",
    "totalMatch",
    "totalMatchValue",
]
OPTIONAL_STOCK_FIELDS = [  # dòng tiền khối ngoại (Radar cần, Portfolio không bắt buộc)
    "totalForeignBuyValue",
    "totalForeignSellValue",
]
EXPECTED_OHLC_FIELDS = ["tradingDate", "open", "high", "low", "close", "volume", "value"]
EXPECTED_INDEX_FIELDS = [  # endpoint indexSummary
    "tradingDate",
    "indexValue",
    "indexChange",
    "indexChangePercentage",
    "totalMatch",
    "totalMatchValue",
    "totalAdvanceStock",
    "totalDeclineStock",
]

# --- Danh mục và phạm vi dữ liệu của đồ án ------------------------------------
PORTFOLIO_SYMBOLS = ["FPT", "HPG", "VCB", "MWG", "VNM"]
INDEX_CODE = "VNINDEX"
HISTORY_DAYS = 365          # tải 12 tháng gần nhất
OVERLAP_DAYS = 5            # mỗi lần cập nhật tải lùi 5 ngày để bắt dữ liệu về muộn/bị sửa

# --- Làm sạch dữ liệu ----------------------------------------------------------
EXCHANGE = {"FPT": "HOSE", "HPG": "HOSE", "VCB": "HOSE", "MWG": "HOSE", "VNM": "HOSE"}
PRICE_BAND = {"HOSE": 0.07, "HNX": 0.10, "UPCOM": 0.15}  # biên độ giá ngày
JUMP_TOLERANCE = 0.005  # sai số làm tròn bước giá khi so với biên độ

# --- Phân tích danh mục ---------------------------------------------------------
PORTFOLIO_FILE = PROJECT_ROOT / "data_sample" / "portfolio.csv"
TRADING_DAYS = 250          # số phiên giao dịch mỗi năm dùng để quy đổi theo năm
RISK_FREE_RATE = 0.045      # lãi suất phi rủi ro giả định (ví dụ), có thể sửa; ghi nguồn trong báo cáo
VAR_LEVEL = 0.95
LIQUIDITY_WINDOW = 20       # số phiên tính khối lượng giao dịch bình quân
STRESS_SHOCKS = [-0.05, -0.10, -0.20]   # VN-Index giảm 5% / 10% / 20%

# Ngưỡng cảnh báo (mỗi ngưỡng là một quy tắc độc lập)
CONCENTRATION_MAX = 0.40    # một mã chiếm quá 40% tổng tài sản
BETA_MAX = 1.2              # Beta danh mục vượt 1,2
CASH_MIN = 0.05             # tiền mặt dưới 5% tổng tài sản
CORR_MAX = 0.8              # hai mã có tương quan lợi suất vượt 0,8
LIQUIDITY_MAX = 0.05        # vị thế vượt 5% giá trị giao dịch bình quân 20 phiên

# --- Giao diện -------------------------------------------------------------------
SAMPLE_DATA_DIR = PROJECT_ROOT / "data_sample"   # bản dữ liệu sạch kèm bài nộp
DISCLAIMER = ("Sản phẩm học thuật phục vụ môn học, không phải khuyến nghị đầu tư. "
              "Ứng dụng không đặt lệnh thật. Danh mục là số minh họa.")

# --- Toàn thị trường -------------------------------------------------------------
UNIVERSE_BOARDS = ["HOSE", "HNX", "UPCOM"]   # các sàn có cổ phiếu để người dùng nhập
STOCK_SYMBOL_REGEX = r"^[A-Z0-9]{3}$"        # cổ phiếu có mã 3 ký tự (loại chứng quyền, quỹ, phái sinh)
MIN_SESSIONS = 60                            # số phiên chung tối thiểu để tính chỉ số