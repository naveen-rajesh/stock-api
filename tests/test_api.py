from fastapi.testclient import TestClient

from main import app


client = TestClient(app)


class FakeFastInfo(dict):
    pass


class FakeTicker:
    def __init__(self, symbol):
        self.symbol = symbol
        self.fast_info = FakeFastInfo(
            {
                "last_price": 200.0,
                "previous_close": 190.0,
                "open": 192.5,
                "last_volume": 12345,
                "market_cap": 1000000,
                "year_high": 250.0,
                "year_low": 100.0,
                "currency": "USD",
            }
        )

    @property
    def info(self):
        return {
            "longName": "Apple Inc.",
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "marketCap": 1000000,
            "trailingPE": 20.5,
            "trailingEps": 10.0,
        }

    def history(self, period="5d", interval="1d"):
        import pandas as pd

        return pd.DataFrame(
            {
                "Open": [190.0, 195.0],
                "High": [201.0, 205.0],
                "Low": [188.0, 193.0],
                "Close": [195.0, 200.0],
                "Volume": [1000, 2000],
            },
            index=pd.to_datetime(["2026-05-30", "2026-06-01"]),
        )


def fake_download(tickers, **kwargs):
    import pandas as pd

    symbols = tickers.split()
    base = pd.DataFrame(
        {
            "Open": [190.0, 195.0],
            "High": [201.0, 205.0],
            "Low": [188.0, 193.0],
            "Close": [195.0, 200.0],
            "Volume": [1000, 2000],
        },
        index=pd.to_datetime(["2026-05-30", "2026-06-01"]),
    )
    if len(symbols) == 1:
        return base

    return pd.concat({symbol: base for symbol in symbols}, axis=1)


def test_health_is_public():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_metadata_is_public():
    response = client.get("/metadata")
    assert response.status_code == 200
    assert response.json()["limits"]["batch_symbols"] == 25


def test_single_quote(monkeypatch):
    monkeypatch.setattr("services.stockdata.yf.Ticker", FakeTicker)
    response = client.get("/stock/AAPL", headers={"X-RapidAPI-Key": "test"})
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["current_price"] == 200.0
    assert body["data"]["change_percent"] == 5.263158


def test_batch_quotes(monkeypatch):
    monkeypatch.setattr("services.stockdata.yf.download", fake_download)
    response = client.get("/stock/quotes?symbols=AAPL,MSFT", headers={"X-RapidAPI-Key": "test"})
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 2
    assert set(body["data"]) == {"AAPL", "MSFT"}


def test_history_query_route(monkeypatch):
    monkeypatch.setattr("services.stockdata.yf.Ticker", FakeTicker)
    response = client.get("/stock/history?symbol=AAPL&days=5", headers={"X-RapidAPI-Key": "test"})
    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_invalid_symbol_returns_400():
    response = client.get("/stock/%24BAD", headers={"X-RapidAPI-Key": "test"})
    assert response.status_code == 400


def test_rapidapi_proxy_secret(monkeypatch):
    monkeypatch.setenv("RAPIDAPI_PROXY_SECRET", "secret")
    response = client.get(
        "/stock/AAPL",
        headers={"X-RapidAPI-Key": "test", "X-RapidAPI-Proxy-Secret": "wrong"},
    )
    assert response.status_code == 403


def test_fake_rapidapi_header_cannot_skip_api_keys(monkeypatch):
    monkeypatch.setattr("services.stockdata.yf.Ticker", FakeTicker)
    monkeypatch.setenv("API_KEYS", "real-key")
    monkeypatch.delenv("RAPIDAPI_PROXY_SECRET", raising=False)
    assert client.get("/stock/AAPL", headers={"X-RapidAPI-Key": "made-up"}).status_code == 401
    assert client.get("/stock/AAPL", headers={"X-API-Key": "real-key"}).status_code == 200


def test_rapidapi_with_correct_secret(monkeypatch):
    monkeypatch.setattr("services.stockdata.yf.Ticker", FakeTicker)
    monkeypatch.setenv("RAPIDAPI_PROXY_SECRET", "secret")
    ok = client.get("/stock/AAPL", headers={"X-RapidAPI-Key": "k", "X-RapidAPI-Proxy-Secret": "secret"})
    assert ok.status_code == 200 and ok.headers["X-API-Auth-Source"] == "rapidapi"
    assert client.get("/stock/AAPL", headers={"X-RapidAPI-Key": "k"}).status_code == 403


def test_lambda_handler_serves_health():
    from lambda_handler import handler
    event = {"version": "2.0", "routeKey": "$default", "rawPath": "/health", "rawQueryString": "",
             "headers": {"host": "x.execute-api.ap-south-1.amazonaws.com"},
             "requestContext": {"http": {"method": "GET", "path": "/health", "sourceIp": "1.2.3.4",
                                         "protocol": "HTTP/1.1"}, "stage": "$default"},
             "isBase64Encoded": False}
    out = handler(event, None)
    assert out["statusCode"] == 200 and '"status":"ok"' in out["body"]
