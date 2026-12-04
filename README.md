# Stock Market API

Low-latency stock quotes, batch quotes, historical OHLCV data, market indices, movers, and fundamentals using **yfinance**.

## Features

✅ **Fast real-time stock prices** with change %, volume, market cap, highs/lows, and currency  
✅ **Batch quotes** for up to 25 symbols in one request  
✅ **Historical OHLCV data** for any date range  
✅ **Detailed fundamentals** (P/E, EPS, debt-to-equity, dividend yield, etc.)  
✅ **Major indices tracking** (Nifty50, Sensex, S&P500, NASDAQ, DAX, FTSE)  
✅ **Top gainers/losers** for the day  
✅ **Stock search** by name or symbol  
✅ **Pre-loaded Indian stocks** (TCS, Reliance, Infosys, HDFC, etc.)  
✅ **RapidAPI-ready** with proxy-secret checks, docs, tests, AWS deployment, and pricing guidance

## Performance

- Quote responses use `fast_info` first and avoid expensive fundamentals calls.
- Quotes are cached for 45 seconds, history for 5 minutes, fundamentals for 30 minutes, and market views for 60 seconds.
- `/stock/quotes` fetches multiple symbols concurrently so apps do not need to call one symbol at a time.

---

## Quick Start

### Installation

```bash
pip install -r requirements-dev.txt
```

### Run the Server

```bash
uvicorn main:app --reload --port 8000
```

Visit `http://localhost:8000/docs` for interactive Swagger UI.

### AWS (Lambda + API Gateway)

The API runs on AWS Lambda behind an API Gateway HTTP API, defined in
`template.yaml` (AWS SAM). FastAPI is served through Mangum; yfinance's cache is
pointed at `/tmp` because the rest of Lambda's filesystem is read-only.

Every push to `main` runs the tests and then deploys from GitHub Actions
(`.github/workflows/deploy.yml`). The workflow signs in to AWS with a
short-lived OIDC role, so no AWS access keys are stored anywhere.

One-time setup:

1. Create the deploy role from `infra/github-oidc.yaml` (CloudFormation, any
   region; set `CreateProvider=false` if the account already trusts GitHub).
2. Put its `RoleArn` output in the repo's Actions variable `AWS_DEPLOY_ROLE_ARN`.
3. Optional secrets: `RAPIDAPI_PROXY_SECRET` (only RapidAPI traffic gets in) and
   `API_KEYS` (comma-separated keys for direct access).

Deploy by hand instead:

```bash
sam build && sam deploy --parameter-overrides RapidApiProxySecret=... ApiKeys=...
```

The stack prints `ApiUrl`; that is the RapidAPI base URL. API Gateway throttles
at 20 requests/second (burst 50) as a cost ceiling.

---

## API Endpoints

### Stock Data

#### `GET /stock/{symbol}`
Get current price and basic info.

**Example:**
```bash
curl http://localhost:8000/stock/TCS.NS
```

**Response:**
```json
{
  "success": true,
  "data": {
    "symbol": "TCS.NS",
    "resolved_symbol": "TCS.NS",
    "current_price": 2394.4,
    "change": -7.0,
    "change_percent": -0.29,
    "open": 2401.2,
    "previous_close": 2401.4,
    "volume": 3791556,
    "market_cap": 8663148265472,
    "52_week_high": 3630.5,
    "52_week_low": 2346.2,
    "currency": "INR",
    "cache": "miss"
  }
}
```

#### `GET /stock/quotes?symbols=AAPL,MSFT,RELIANCE`
Get current quotes for multiple symbols in one request.

**Example:**
```bash
curl "http://localhost:8000/stock/quotes?symbols=AAPL,MSFT,RELIANCE"
```

**Response:**
```json
{
  "success": true,
  "requested": 3,
  "count": 3,
  "missing": [],
  "data": {
    "AAPL": {
      "symbol": "AAPL",
      "current_price": 200.0,
      "change_percent": 1.5
    }
  }
}
```

---

#### `GET /stock/{symbol}/history?days=30`
Get OHLCV historical data.

**Parameters:**
- `days` (int, 1-365): Number of historical days. Default: 30.

**Example:**
```bash
curl "http://localhost:8000/stock/RELIANCE/history?days=7"
```

**Response:**
```json
{
  "success": true,
  "symbol": "RELIANCE",
  "days": 7,
  "count": 5,
  "data": [
    {
      "date": "2026-05-04",
      "open": 1433.4,
      "high": 1467.4,
      "low": 1433.4,
      "close": 1463.1,
      "volume": 24035700
    }
  ]
}
```

You can also call the same history endpoint with the symbol as a query parameter:

```bash
curl "http://localhost:8000/stock/history?symbol=RELIANCE&days=7"
```

---

#### `GET /stock/{symbol}/info`
Get detailed fundamentals (P/E, market cap, EPS, sector, industry, debt ratios, etc.).

**Example:**
```bash
curl http://localhost:8000/stock/INFY/info
```

---

### Market Data

#### `GET /market/indices`
Get all major indices.

**Example:**
```bash
curl http://localhost:8000/market/indices
```

**Returns data for:** Nifty50, Sensex, S&P500, NASDAQ, DAX, FTSE

---

#### `GET /market/indices/{index}`
Get specific index.

**Example:**
```bash
curl http://localhost:8000/market/indices/NIFTY50
```

---

#### `GET /market/movers?market=india&limit=10`
Get top gainers and losers for the day.

**Parameters:**
- `market` (string): `india` or `us`. Default: `india`.
- `limit` (int, 1-50): Number of top movers. Default: 10.

**Example:**
```bash
curl "http://localhost:8000/market/movers?market=india&limit=5"
```

**Response:**
```json
{
  "success": true,
  "market": "india",
  "data": {
    "gainers": [
      {
        "symbol": "ASIANPAINT.NS",
        "name": "Asian Paints Limited",
        "price": 2599.9,
        "change_percent": 2.74,
        "change": 69.3
      }
    ],
    "losers": [
      {
        "symbol": "HDFCBANK.NS",
        "name": "HDFC Bank Limited",
        "price": 780.85,
        "change_percent": -1.91,
        "change": -15.2
      }
    ]
  }
}
```

---

#### `GET /market/search?q=reliance`
Search stocks by name or symbol.

**Example:**
```bash
curl "http://localhost:8000/market/search?q=infosys"
```

**Response:**
```json
{
  "success": true,
  "query": "infosys",
  "count": 1,
  "data": [
    {
      "name": "INFY",
      "symbol": "INFY.NS",
      "exchange": "NSE"
    }
  ]
}
```

---

## Supported Stocks

### **Global Markets Supported** 🌍

You can fetch data for **ANY stock from any global market** using yfinance. Here are the major exchanges:

| Market | Format | Example |
|--------|--------|---------|
| **India (NSE)** | `SYMBOL.NS` or just `SYMBOL` | `TCS.NS`, `INFY`, `RELIANCE` |
| **USA (NASDAQ/NYSE)** | `SYMBOL` | `AAPL`, `GOOGL`, `MSFT`, `TSLA` |
| **Germany (Xetra)** | `SYMBOL.DE` | `BMW.DE`, `SAP.DE` |
| **Netherlands (Euronext)** | `SYMBOL.AS` | `ASML.AS`, `PHIA.AS` |
| **UK (LSE)** | `SYMBOL.L` | `SHEL.L`, `BP.L` |
| **Canada (TSX)** | `SYMBOL.TO` | `RY.TO`, `TD.TO` |
| **Japan (Tokyo)** | `SYMBOL.T` | `7203.T`, `6758.T` |
| **Hong Kong** | `SYMBOL.HK` | `0700.HK`, `0388.HK` |
| **Brazil (B3)** | `SYMBOL.SA` | `VALE3.SA` |
| **Australia (ASX)** | `SYMBOL.AX` | `BHP.AX` |

### Pre-loaded Indian Stocks

For convenience, these Indian stocks are pre-loaded (no exchange suffix needed):

---

## Supported Indices

| Name | Symbol |
|------|--------|
| Nifty 50 | NIFTY50 |
| BSE Sensex | SENSEX |
| S&P 500 | SP500 |
| NASDAQ | NASDAQ |
| Dow Jones | DOWJONES |
| DAX | DAX |
| FTSE 100 | FTSE |

---

## Example Usage

### Python

```python
import requests

# Get current price - India
response = requests.get("http://localhost:8000/stock/TCS.NS")
print(response.json())

# Get current price - USA
response = requests.get("http://localhost:8000/stock/AAPL")
print(response.json())

# Get current price - Germany
response = requests.get("http://localhost:8000/stock/BMW.DE")
print(response.json())

# Get 30-day history
response = requests.get("http://localhost:8000/stock/AAPL/history?days=30")
print(response.json())

# Get top gainers in Indian market
response = requests.get("http://localhost:8000/market/movers?market=india&limit=10")
print(response.json())

# Get top gainers in US market
response = requests.get("http://localhost:8000/market/movers?market=us&limit=10")
print(response.json())

# Search stocks
response = requests.get("http://localhost:8000/market/search?q=infosys")
print(response.json())
```

### JavaScript/Node.js

```javascript
// Get Apple stock
fetch('http://localhost:8000/stock/AAPL')
  .then(res => res.json())
  .then(data => console.log(data))

// Get BMW stock (Germany)
fetch('http://localhost:8000/stock/BMW.DE')
  .then(res => res.json())
  .then(data => console.log(data))

// Get Nifty50 index
fetch('http://localhost:8000/market/indices/NIFTY50')
  .then(res => res.json())
  .then(data => console.log(data))

// Get NASDAQ index
fetch('http://localhost:8000/market/indices/NASDAQ')
  .then(res => res.json())
  .then(data => console.log(data))
```

### Curl Examples

```bash
# Apple (USA)
curl http://localhost:8000/stock/AAPL

# Infosys (India)
curl http://localhost:8000/stock/INFY

# BMW (Germany)
curl http://localhost:8000/stock/BMW.DE

# ASML (Netherlands)
curl http://localhost:8000/stock/ASML.AS

# Tesla with 30-day history
curl "http://localhost:8000/stock/TSLA/history?days=30"

# Top gainers in US market
curl "http://localhost:8000/market/movers?market=us&limit=5"
```

---

## Data Source

This API uses **yfinance** which fetches data from Yahoo Finance in real time. Data freshness depends on Yahoo Finance availability and market trading hours.

- **No API keys required**
- **No rate limiting**
- **Completely free**
- **Global stock coverage**

---

## Documentation

- **Swagger UI**: Visit `/docs` after starting the server
- **ReDoc**: Visit `/redoc` after starting the server

---

## Deployment

The API is ready to deploy on any platform that supports Python/FastAPI:
- **Fly.io** (recommended for this region)
- **Render.com**
- **Heroku**
- **AWS, GCP, Azure**
- **Docker** (included: Dockerfile)

No environment variables needed—this API works out of the box!

---

## Error Handling

All errors return a standard JSON response:

```json
{
  "detail": "Stock symbol not found"
}
```

---

## License

MIT - Free to use and modify.

---

## Support

For issues or feature requests, create an issue in the repository.
