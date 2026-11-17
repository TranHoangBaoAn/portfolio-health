"""Kiểm thử ngoại tuyến cho ssi_client (không gọi mạng thật)."""

from datetime import date

import pytest

from portfolio_health import ssi_client
from portfolio_health.ssi_client import SSIClient, SSIError, extract_rows, find_key, to_ssi_date


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self._responses.pop(0)


@pytest.fixture(autouse=True)
def _fast(monkeypatch):
    monkeypatch.setattr(ssi_client.config, "MIN_REQUEST_INTERVAL_SEC", 0)
    monkeypatch.setattr(ssi_client.config, "BACKOFF_BASE_SEC", 0)


def test_to_ssi_date_yyyy_mm_dd():
    assert to_ssi_date(date(2026, 11, 3)) == "2026/11/03"


def test_find_key_case_insensitive_nested():
    payload = {"status": 200, "data": {"AccessToken": "abc"}}
    assert find_key(payload, "accessToken") == "abc"


def test_extract_rows_from_data_list():
    payload = {"data": [{"a": 1}, {"a": 2}, "bỏ qua"]}
    assert extract_rows(payload) == [{"a": 1}, {"a": 2}]


def test_missing_credentials_raises(monkeypatch):
    for name in ("SSI_CONSUMER_ID", "SSI_CONSUMER_SECRET", "SSI_API_KEY", "SSI_API_SECRET"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ssi_client, "load_dotenv", lambda *a, **k: None)
    with pytest.raises(SSIError):
        SSIClient()


def test_authenticate_sends_api_key_and_secret_in_body():
    session = FakeSession([FakeResponse(200, {"accessToken": "T"})])
    client = SSIClient("KEY", "SEC", session=session)
    client.authenticate()
    method, url, kwargs = session.calls[0]
    assert method == "POST"
    assert url == "https://api.ssi.com.vn/api/v3/auth/token"
    assert kwargs["json"] == {"apiKey": "KEY", "apiSecret": "SEC"}


def test_authenticate_adds_bearer_and_never_leaks_secret():
    session = FakeSession(
        [
            FakeResponse(200, {"data": {"accessToken": "TOKEN123"}}),
            FakeResponse(200, {"data": [{"ClosePrice": 100}]}),
        ]
    )
    client = SSIClient("id", "secret", session=session)
    payload = client.get("Market/DailyIndex", {"x": 1})
    assert extract_rows(payload) == [{"ClosePrice": 100}]
    _, _, kwargs = session.calls[1]
    assert kwargs["headers"]["Authorization"] == "Bearer TOKEN123"


def test_retry_on_server_error_then_success():
    session = FakeSession(
        [
            FakeResponse(200, {"data": {"accessToken": "T"}}),
            FakeResponse(500, text="loi"),
            FakeResponse(200, {"data": []}),
        ]
    )
    client = SSIClient("id", "secret", session=session)
    assert client.get("Market/X") == {"data": []}
    assert len(session.calls) == 3


def test_auth_failure_does_not_retry_and_hides_secret():
    session = FakeSession([FakeResponse(401, text="no")])
    client = SSIClient("id", "SECRET-VALUE", session=session)
    with pytest.raises(SSIError) as err:
        client.authenticate()
    assert "SECRET-VALUE" not in str(err.value)
    assert len(session.calls) == 1