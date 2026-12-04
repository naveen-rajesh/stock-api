# RapidAPI Listing Guide

## Production Setup

Use the API Gateway URL as the RapidAPI target URL. It's the `ApiUrl` output of
the `stock-api` CloudFormation stack (also printed in each deploy's job summary):

```text
https://<api-id>.execute-api.ap-south-1.amazonaws.com
```

RapidAPI proxy host:

```text
real-time-stock-api.p.rapidapi.com
```

Recommended private proxy secret:

- Add `RAPIDAPI_PROXY_SECRET` as a GitHub Actions secret; the next deploy passes it to Lambda.
- Add the same value as a RapidAPI secret header named `X-RapidAPI-Proxy-Secret`.
- RapidAPI users should only see `X-RapidAPI-Key` and `X-RapidAPI-Host`.

## Suggested Listing Copy

Short description:

```text
Low-latency global stock market data API with real-time quotes, batch quotes, OHLCV history, market indices, movers, and fundamentals.
```

Long description:

```text
Real Time Stock API provides fast market data for US, Indian NSE, indices, and global yfinance-compatible symbols. It is optimized for RapidAPI with short-lived quote caching, batch quote support, market movers, OHLCV history, fundamentals, health checks, and clean JSON responses.
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Public health check |
| GET | `/metadata` | API capabilities and cache TTLs |
| GET | `/stock/{symbol}` | Fast current quote |
| GET | `/stock/quotes?symbols=AAPL,MSFT,RELIANCE` | Batch quotes |
| GET | `/stock/{symbol}/history?days=30` | Daily OHLCV history |
| GET | `/stock/history?symbol=AAPL&days=30` | Query-style history |
| GET | `/stock/{symbol}/info` | Fundamentals and company profile |
| GET | `/market/indices` | Major market indices |
| GET | `/market/indices/{index}` | One index, such as `SP500` |
| GET | `/market/movers?market=us&limit=5` | Gainers and losers |
| GET | `/market/search?q=apple` | Symbol search |

## Monetization

RapidAPI should own billing and marketplace quotas. App-side rate limiting is only a backstop.

Recommended public plans:

| Plan | Price | Included requests | Overage |
|---|---:|---:|---:|
| Basic | Free | 500/month | none |
| Pro | $29/month | 25,000/month | $0.002/request |
| Ultra | $59/month | 100,000/month | $0.001/request |
| Mega | $99/month | 300,000/month | $0.0008/request |

Use endpoint-level rate limiting in RapidAPI if available:

- Basic: 30 requests/minute
- Pro: 180 requests/minute
- Ultra: 500 requests/minute
- Mega: 1000 requests/minute

## RapidAPI Tests

Create RapidAPI tests for:

1. `/health` returns `200` and `status=ok`.
2. `/metadata` returns `200`.
3. `/stock/AAPL` returns `200` and `success=true`.
4. `/stock/quotes?symbols=AAPL,MSFT` returns at least two quote objects.
5. `/stock/AAPL/history?days=5` returns OHLCV rows.
6. `/market/indices` returns major indices.
7. `/market/search?q=apple` returns search results.

Manual smoke test:

```bash
RAPIDAPI_KEY=your-key RAPIDAPI_HOST=real-time-stock-api.p.rapidapi.com \
  python smoke_api.py https://real-time-stock-api.p.rapidapi.com
```
