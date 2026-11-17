"""Máy khách gọi SSI API v3 (https://api.ssi.com.vn).

Trách nhiệm duy nhất của file này: xác thực, gửi yêu cầu, giới hạn tần suất,
thử lại khi lỗi tạm thời. Không chứa logic tài chính.

Bảo mật: không bao giờ ghi khóa, bí mật hay token ra log hoặc thông báo lỗi.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv

from . import config

log = logging.getLogger(__name__)


class SSIError(Exception):
    """Lỗi khi làm việc với SSI API. Thông báo không chứa khóa hay token."""


def now_vn() -> datetime:
    """Giờ hiện tại theo Asia/Ho_Chi_Minh (không phụ thuộc giờ của máy)."""
    return datetime.now(ZoneInfo(config.TZ_NAME))


def to_ssi_date(d: date) -> str:
    """Đổi ngày sang định dạng YYYY/MM/DD mà SSI v3 yêu cầu."""
    return d.strftime(config.SSI_DATE_FORMAT)


def to_ssi_start(d: date) -> str:
    """Đầu ngày, dùng cho endpoint ohlc (cần cả giờ)."""
    return to_ssi_date(d) + " 00:00:00"


def to_ssi_end(d: date) -> str:
    """Cuối ngày, dùng cho endpoint ohlc (cần cả giờ)."""
    return to_ssi_date(d) + " 23:59:59"


def find_key(obj: Any, key: str) -> Any:
    """Tìm giá trị của khóa (không phân biệt hoa thường) trong cấu trúc lồng nhau."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() == key.lower():
                return v
        for v in obj.values():
            found = find_key(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = find_key(item, key)
            if found is not None:
                return found
    return None


def extract_rows(payload: Any) -> list[dict]:
    """Lấy danh sách dòng dữ liệu từ phản hồi của SSI (thường nằm trong khóa 'data')."""
    data = find_key(payload, "data") if isinstance(payload, dict) else payload
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
    return []


class SSIClient:
    def __init__(
        self,
        consumer_id: str | None = None,
        consumer_secret: str | None = None,
        session: requests.Session | None = None,
    ) -> None:
        load_dotenv(config.PROJECT_ROOT / ".env")
        # Chấp nhận cả tên mới (SSI_API_KEY) và tên cũ (SSI_CONSUMER_ID) trong .env
        self._api_key = (
            consumer_id or os.getenv("SSI_API_KEY") or os.getenv("SSI_CONSUMER_ID") or ""
        ).strip()
        self._api_secret = (
            consumer_secret or os.getenv("SSI_API_SECRET") or os.getenv("SSI_CONSUMER_SECRET") or ""
        ).strip()
        if not self._api_key or not self._api_secret:
            raise SSIError(
                "Thiếu khóa API. Hãy điền SSI_CONSUMER_ID và SSI_CONSUMER_SECRET "
                "(API key và API secret) vào file .env ở thư mục gốc dự án."
            )
        self._session = session or requests.Session()
        self._token: str | None = None
        self._last_call = 0.0

    # ------------------------------------------------------------------ nội bộ
    def _throttle(self) -> None:
        wait = config.MIN_REQUEST_INTERVAL_SEC - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    def _auth_header(self) -> str:
        token = self._token or ""
        return token if token.lower().startswith("bearer ") else f"Bearer {token}"

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
        auth: bool = True,
    ) -> Any:
        url = config.BASE_URL.rstrip("/") + "/" + path.lstrip("/")
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = self._auth_header()

        last_problem = "không rõ"
        for attempt in range(1, config.MAX_RETRIES + 1):
            self._throttle()
            try:
                resp = self._session.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=headers,
                    timeout=config.REQUEST_TIMEOUT_SEC,
                )
            except requests.RequestException as exc:
                last_problem = f"lỗi mạng ({type(exc).__name__})"
            else:
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise SSIError(f"{path}: phản hồi không phải JSON") from exc
                if resp.status_code in (401, 403):
                    raise SSIError(
                        f"{path}: bị từ chối (HTTP {resp.status_code}). "
                        "Kiểm tra khóa API, quyền truy cập hoặc địa chỉ IP đã đăng ký."
                    )
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_problem = f"HTTP {resp.status_code}"
                else:
                    raise SSIError(f"{path}: HTTP {resp.status_code}: {resp.text[:200]}")

            log.warning("Gọi %s lần %d/%d thất bại: %s", path, attempt, config.MAX_RETRIES, last_problem)
            time.sleep(config.BACKOFF_BASE_SEC * attempt)

        raise SSIError(f"{path}: thất bại sau {config.MAX_RETRIES} lần thử ({last_problem})")

    # ----------------------------------------------------------------- công khai
    def authenticate(self) -> None:
        """Lấy access token từ SSI và giữ trong bộ nhớ (không ghi ra đâu cả)."""
        payload = self._request(
            "POST",
            config.EP_TOKEN,
            json_body={"apiKey": self._api_key, "apiSecret": self._api_secret},
            auth=False,
        )
        token = find_key(payload, "accessToken")
        if not token or not isinstance(token, str):
            status = find_key(payload, "message") or find_key(payload, "status")
            raise SSIError(f"Không nhận được accessToken (phản hồi: {status}). Kiểm tra lại khóa API.")
        self._token = token

    def get(self, path: str, params: dict | None = None) -> Any:
        """Gọi GET một endpoint dữ liệu. Tự xác thực nếu chưa có token."""
        if self._token is None:
            self.authenticate()
        return self._request("GET", path, params=params)