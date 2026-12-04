"""Stock data service backed by yfinance with short-lived in-memory caching."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


QUOTE_TTL_SECONDS = 45
HISTORY_TTL_SECONDS = 300
FUNDAMENTALS_TTL_SECONDS = 1800
MARKET_TTL_SECONDS = 60
MAX_BATCH_SYMBOLS = 25
MAX_WORKERS = 8

_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,19}$")
_CACHE_LOCK = threading.Lock()
_CACHE: Dict[str, Tuple[float, Any]] = {}


class _LazyModule:
    def __init__(self, module_name: str):
        object.__setattr__(self, "_module_name", module_name)
        object.__setattr__(self, "_module", None)
        object.__setattr__(self, "_overrides", {})

    def _load(self) -> Any:
        module = object.__getattribute__(self, "_module")
        if module is None:
            module_name = object.__getattribute__(self, "_module_name")
            module = __import__(module_name)
            object.__setattr__(self, "_module", module)
        return module

    def __getattr__(self, name: str) -> Any:
        overrides = object.__getattribute__(self, "_overrides")
        if name in overrides:
            return overrides[name]
        return getattr(self._load(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in {"_module_name", "_module", "_overrides"}:
            object.__setattr__(self, name, value)
            return
        object.__getattribute__(self, "_overrides")[name] = value

    def __delattr__(self, name: str) -> None:
        # undoes a __setattr__ override (test fakes); the real module is untouched
        object.__getattribute__(self, "_overrides").pop(name, None)


pd = _LazyModule("pandas")
yf = _LazyModule("yfinance")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_cached(key: str) -> Any:
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if not item:
            return None
        expires_at, value = item
        if expires_at <= time.time():
            _CACHE.pop(key, None)
            return None
        return value


def _set_cached(key: str, value: Any, ttl_seconds: int) -> Any:
    with _CACHE_LOCK:
        _CACHE[key] = (time.time() + ttl_seconds, value)
    return value


def _safe_float(value: Any) -> Optional[float]:
    try:
        if value is None or value != value:
            return None
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> Optional[int]:
    try:
        if value is None or value != value:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _fast_info_value(fast_info: Any, key: str) -> Any:
    try:
        if hasattr(fast_info, "get"):
            return fast_info.get(key)
        if hasattr(fast_info, "__getitem__"):
            return fast_info[key]
        return getattr(fast_info, key)
    except Exception:
        return None


def _first_fast_info_value(fast_info: Any, *keys: str) -> Any:
    for key in keys:
        value = _fast_float_or_raw(fast_info, key)
        if value is not None:
            return value
    return None


def _fast_float_or_raw(fast_info: Any, key: str) -> Any:
    value = _fast_info_value(fast_info, key)
    return None if value == "nan" else value


def _clean_symbol(symbol: str) -> str:
    cleaned = symbol.upper().strip()
    if not _SYMBOL_RE.match(cleaned):
        raise ValueError("Invalid symbol. Use letters, numbers, dot, dash, or underscore.")
    return cleaned


def _quote_from_frame(symbol: str, resolved_symbol: str, df: Any) -> Optional[Dict[str, Any]]:
    if df.empty or "Close" not in df:
        return None

    clean_df = df.dropna(subset=["Close"])
    if clean_df.empty:
        return None

    latest = clean_df.iloc[-1]
    previous = clean_df.iloc[-2] if len(clean_df) > 1 else latest
    current_price = _safe_float(latest["Close"])
    previous_close = _safe_float(previous["Close"])
    if current_price is None:
        return None

    change = round(current_price - previous_close, 6) if previous_close else None
    return {
        "symbol": symbol.upper().strip(),
        "resolved_symbol": resolved_symbol,
        "current_price": current_price,
        "change": change,
        "change_percent": round((change / previous_close) * 100, 6) if change is not None and previous_close else None,
        "open": _safe_float(latest["Open"]) if "Open" in clean_df else None,
        "previous_close": previous_close,
        "volume": _safe_int(latest["Volume"]) if "Volume" in clean_df else None,
        "market_cap": None,
        "day_high": _safe_float(latest["High"]) if "High" in clean_df else None,
        "day_low": _safe_float(latest["Low"]) if "Low" in clean_df else None,
        "52_week_high": None,
        "52_week_low": None,
        "currency": None,
        "timestamp": _now_iso(),
        "cache": "miss",
    }


def _download_quote_frames(symbols: List[str]) -> Dict[str, Any]:
    data = yf.download(
        tickers=" ".join(symbols),
        period="5d",
        interval="1d",
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
        timeout=10,
    )
    if data.empty:
        return {}

    frames: Dict[str, Any] = {}
    for symbol in symbols:
        frame = _extract_symbol_frame(data, symbol, len(symbols) == 1)
        if frame is not None and not frame.empty:
            frames[symbol] = frame
    return frames


def _extract_symbol_frame(data: Any, symbol: str, single_symbol: bool) -> Optional[Any]:
    if not isinstance(data.columns, pd.MultiIndex):
        return data if single_symbol else None

    level_names = list(data.columns.names)
    for level_name in ("Ticker", "Symbols"):
        if level_name in level_names:
            try:
                return data.xs(symbol, level=level_name, axis=1)
            except Exception:
                pass

    for level in range(data.columns.nlevels):
        try:
            values = data.columns.get_level_values(level)
            if symbol in values:
                return data.xs(symbol, level=level, axis=1)
        except Exception:
            continue

    return None


class StockDataService:
    """Fetch quote, history, and market data from Yahoo Finance."""

    INDICES = {
        "NIFTY50": "^NSEI",
        "SENSEX": "^BSESN",
        "SP500": "^GSPC",
        "NASDAQ": "^IXIC",
        "DOWJONES": "^DJI",
        "DAX": "^GDAXI",
        "FTSE": "^FTSE",
    }

    INDIAN_STOCKS = {
        "TCS": ("TCS.NS", "Tata Consultancy Services", "NSE"),
        "RELIANCE": ("RELIANCE.NS", "Reliance Industries", "NSE"),
        "INFY": ("INFY.NS", "Infosys", "NSE"),
        "WIPRO": ("WIPRO.NS", "Wipro", "NSE"),
        "BAJAJFINSV": ("BAJAJFINSV.NS", "Bajaj Finserv", "NSE"),
        "HDFCBANK": ("HDFCBANK.NS", "HDFC Bank", "NSE"),
        "ICICIBANK": ("ICICIBANK.NS", "ICICI Bank", "NSE"),
        "KOTAK": ("KOTAK.NS", "Kotak Mahindra Bank", "NSE"),
        "LT": ("LT.NS", "Larsen & Toubro", "NSE"),
        "ASIANPAINT": ("ASIANPAINT.NS", "Asian Paints", "NSE"),
    }

    US_STOCKS = {
        "AAPL": "Apple",
        "MSFT": "Microsoft",
        "GOOGL": "Alphabet",
        "AMZN": "Amazon",
        "TSLA": "Tesla",
        "META": "Meta Platforms",
        "NVDA": "NVIDIA",
        "JPM": "JPMorgan Chase",
        "V": "Visa",
        "WMT": "Walmart",
    }

    @staticmethod
    def get_stock_price(symbol: str) -> Optional[Dict[str, Any]]:
        normalized_symbol = _normalize_symbol(symbol)
        cache_key = f"quote:{normalized_symbol}"
        cached = _get_cached(cache_key)
        if cached is not None:
            return {**cached, "cache": "hit"}

        try:
            ticker = yf.Ticker(normalized_symbol)
            fast_info = ticker.fast_info

            current_price = _safe_float(_first_fast_info_value(fast_info, "last_price", "lastPrice"))
            previous_close = _safe_float(
                _first_fast_info_value(
                    fast_info,
                    "previous_close",
                    "previousClose",
                    "regular_market_previous_close",
                    "regularMarketPreviousClose",
                )
            )
            open_price = _safe_float(_first_fast_info_value(fast_info, "open", "regularMarketOpen"))
            volume = _safe_int(_first_fast_info_value(fast_info, "last_volume", "lastVolume"))

            if current_price is None:
                hist = ticker.history(period="5d", interval="1d")
                if hist.empty:
                    return None
                current_price = _safe_float(hist["Close"].iloc[-1])
                previous_close = previous_close or _safe_float(hist["Close"].iloc[-2] if len(hist) > 1 else None)
                open_price = open_price or _safe_float(hist["Open"].iloc[-1])
                volume = volume or (_safe_int(hist["Volume"].iloc[-1]) if "Volume" in hist else None)

            if current_price is None:
                return None

            change = None
            change_percent = None
            if previous_close:
                change = round(current_price - previous_close, 6)
                change_percent = round((change / previous_close) * 100, 6)

            data = {
                "symbol": symbol.upper().strip(),
                "resolved_symbol": normalized_symbol,
                "current_price": current_price,
                "change": change,
                "change_percent": change_percent,
                "open": open_price,
                "previous_close": previous_close,
                "volume": volume,
                "market_cap": _safe_int(_first_fast_info_value(fast_info, "market_cap", "marketCap")),
                "day_high": _safe_float(_first_fast_info_value(fast_info, "day_high", "dayHigh")),
                "day_low": _safe_float(_first_fast_info_value(fast_info, "day_low", "dayLow")),
                "52_week_high": _safe_float(_first_fast_info_value(fast_info, "year_high", "yearHigh")),
                "52_week_low": _safe_float(_first_fast_info_value(fast_info, "year_low", "yearLow")),
                "currency": _first_fast_info_value(fast_info, "currency"),
                "timestamp": _now_iso(),
                "cache": "miss",
            }
            return _set_cached(cache_key, data, QUOTE_TTL_SECONDS)
        except Exception:
            return None

    @staticmethod
    def get_batch_quotes(symbols: List[str]) -> Dict[str, Any]:
        unique_symbols = []
        for symbol in symbols:
            cleaned = symbol.strip()
            if cleaned and cleaned.upper() not in {item.upper() for item in unique_symbols}:
                unique_symbols.append(cleaned)

        if len(unique_symbols) > MAX_BATCH_SYMBOLS:
            raise ValueError(f"Maximum {MAX_BATCH_SYMBOLS} symbols are allowed per request")

        resolved_by_input: Dict[str, str] = {}
        for symbol in unique_symbols:
            resolved_by_input[symbol] = _normalize_symbol(symbol)

        quotes: Dict[str, Dict[str, Any]] = {}
        missing: List[str] = []
        unresolved: List[str] = []
        download_symbols: List[str] = []
        for original, resolved in resolved_by_input.items():
            cached = _get_cached(f"quote:{resolved}")
            if cached is not None:
                quotes[original.upper()] = {**cached, "cache": "hit"}
            else:
                unresolved.append(original)
                download_symbols.append(resolved)

        if download_symbols:
            frames = _download_quote_frames(download_symbols)
            for original in unresolved:
                resolved = resolved_by_input[original]
                frame = frames.get(resolved)
                quote = _quote_from_frame(original, resolved, frame) if frame is not None else None
                if quote:
                    quotes[original.upper()] = _set_cached(f"quote:{resolved}", quote, QUOTE_TTL_SECONDS)
                else:
                    missing.append(original.upper())

        return {"quotes": quotes, "missing": missing}

    @staticmethod
    def get_resolved_quotes(symbols: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
        cached = {}
        missing_symbols: Dict[str, str] = {}
        for key, symbol in symbols.items():
            item = _get_cached(f"quote:{symbol}")
            if item is not None:
                cached[key] = {**item, "cache": "hit"}
            else:
                missing_symbols[key] = symbol

        if missing_symbols:
            frames = _download_quote_frames(list(missing_symbols.values()))
            for key, symbol in missing_symbols.items():
                frame = frames.get(symbol)
                quote = _quote_from_frame(key, symbol, frame) if frame is not None else None
                if quote:
                    cached[key] = _set_cached(f"quote:{symbol}", quote, QUOTE_TTL_SECONDS)

        return cached

    @staticmethod
    def get_stock_history(symbol: str, days: int = 30) -> Optional[List[Dict[str, Any]]]:
        normalized_symbol = _normalize_symbol(symbol)
        cache_key = f"history:{normalized_symbol}:{days}"
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached

        try:
            ticker = yf.Ticker(normalized_symbol)
            df = ticker.history(period=f"{days}d", interval="1d")
            if df.empty:
                return None

            result = [
                {
                    "date": index.strftime("%Y-%m-%d"),
                    "open": _safe_float(row["Open"]),
                    "high": _safe_float(row["High"]),
                    "low": _safe_float(row["Low"]),
                    "close": _safe_float(row["Close"]),
                    "volume": _safe_int(row["Volume"]) or 0,
                }
                for index, row in df.iterrows()
            ]
            return _set_cached(cache_key, result, HISTORY_TTL_SECONDS)
        except Exception:
            return None

    @staticmethod
    def get_stock_info(symbol: str) -> Optional[Dict[str, Any]]:
        normalized_symbol = _normalize_symbol(symbol)
        cache_key = f"fundamentals:{normalized_symbol}"
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached

        try:
            data = yf.Ticker(normalized_symbol).info
            if not data:
                return None

            result = {
                "symbol": symbol.upper().strip(),
                "resolved_symbol": normalized_symbol,
                "name": data.get("longName") or data.get("shortName") or "",
                "sector": data.get("sector"),
                "industry": data.get("industry"),
                "employees": data.get("fullTimeEmployees"),
                "website": data.get("website"),
                "market_cap": data.get("marketCap"),
                "pe_ratio": data.get("trailingPE"),
                "forward_pe": data.get("forwardPE"),
                "peg_ratio": data.get("pegRatio"),
                "price_to_book": data.get("priceToBook"),
                "eps": data.get("trailingEps"),
                "revenue": data.get("totalRevenue"),
                "net_income": data.get("netIncomeToCommon"),
                "debt_to_equity": data.get("debtToEquity"),
                "current_ratio": data.get("currentRatio"),
                "roe": data.get("returnOnEquity"),
                "dividend_yield": data.get("dividendYield"),
                "52_week_high": data.get("fiftyTwoWeekHigh"),
                "52_week_low": data.get("fiftyTwoWeekLow"),
                "200_day_average": data.get("twoHundredDayAverage"),
                "50_day_average": data.get("fiftyDayAverage"),
                "timestamp": _now_iso(),
            }
            return _set_cached(cache_key, result, FUNDAMENTALS_TTL_SECONDS)
        except Exception:
            return None

    @staticmethod
    def get_index_data(index_name: str) -> Optional[Dict[str, Any]]:
        index_key = index_name.upper()
        symbol = StockDataService.INDICES.get(index_key)
        if not symbol:
            return None

        cache_key = f"index:{index_key}"
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached

        quote = StockDataService.get_resolved_quotes({index_key: symbol}).get(index_key)
        if not quote:
            return None

        result = {
            "index": index_key,
            "symbol": symbol,
            "current_price": quote["current_price"],
            "change": quote["change"],
            "change_percent": quote["change_percent"],
            "52_week_high": quote["52_week_high"],
            "52_week_low": quote["52_week_low"],
            "timestamp": quote["timestamp"],
        }
        return _set_cached(cache_key, result, MARKET_TTL_SECONDS)

    @staticmethod
    def get_all_indices() -> Dict[str, Dict[str, Any]]:
        cached = _get_cached("indices:all")
        if cached is not None:
            return cached

        result: Dict[str, Dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(StockDataService.INDICES))) as executor:
            futures = {
                executor.submit(StockDataService.get_index_data, index_name): index_name
                for index_name in StockDataService.INDICES
            }
            for future in as_completed(futures):
                index_name = futures[future]
                data = future.result()
                if data:
                    result[index_name] = data
        return _set_cached("indices:all", result, MARKET_TTL_SECONDS)

    @staticmethod
    def search_stocks(query: str) -> List[Dict[str, str]]:
        query_lower = query.strip().lower()
        if not query_lower:
            return []

        results = []
        for name, (symbol, company, exchange) in StockDataService.INDIAN_STOCKS.items():
            if query_lower in name.lower() or query_lower in company.lower() or query_lower in symbol.lower():
                results.append({"name": company, "symbol": symbol, "exchange": exchange})

        for symbol, company in StockDataService.US_STOCKS.items():
            if query_lower in symbol.lower() or query_lower in company.lower():
                results.append({"name": company, "symbol": symbol, "exchange": "US"})

        if _SYMBOL_RE.match(query_lower.upper()) and not any(item["symbol"] == query_lower.upper() for item in results):
            results.append({"name": query_lower.upper(), "symbol": query_lower.upper(), "exchange": "AUTO"})

        return results[:20]

    @staticmethod
    def get_top_gainers_losers(market: str = "india", limit: int = 10) -> Dict[str, List[Dict[str, Any]]]:
        market_key = market.lower().strip()
        cache_key = f"movers:{market_key}:{limit}"
        cached = _get_cached(cache_key)
        if cached is not None:
            return cached

        symbols = (
            [item[0] for item in StockDataService.INDIAN_STOCKS.values()]
            if market_key == "india"
            else list(StockDataService.US_STOCKS.keys())
        )
        batch = StockDataService.get_batch_quotes(symbols)
        stock_data = [
            {
                "symbol": quote["resolved_symbol"],
                "price": quote["current_price"],
                "change_percent": quote["change_percent"] or 0,
                "change": quote["change"] or 0,
            }
            for quote in batch["quotes"].values()
            if quote.get("change_percent") is not None
        ]
        stock_data.sort(key=lambda item: item["change_percent"], reverse=True)

        result = {"gainers": stock_data[:limit], "losers": stock_data[-limit:][::-1]}
        return _set_cached(cache_key, result, MARKET_TTL_SECONDS)

    @staticmethod
    def metadata() -> Dict[str, Any]:
        return {
            "service": "Real Time Stock API",
            "version": "2.1.0",
            "provider": "Yahoo Finance via yfinance",
            "cache_ttl_seconds": {
                "quotes": QUOTE_TTL_SECONDS,
                "history": HISTORY_TTL_SECONDS,
                "fundamentals": FUNDAMENTALS_TTL_SECONDS,
                "market": MARKET_TTL_SECONDS,
            },
            "limits": {"batch_symbols": MAX_BATCH_SYMBOLS, "history_days": 365},
            "markets": ["US", "India NSE", "global yfinance symbols"],
            "indices": list(StockDataService.INDICES.keys()),
        }

    @staticmethod
    def _quote_symbol(symbol: str) -> Optional[Dict[str, Any]]:
        try:
            ticker = yf.Ticker(symbol)
            fast_info = ticker.fast_info
            current_price = _safe_float(_first_fast_info_value(fast_info, "last_price", "lastPrice"))
            previous_close = _safe_float(_first_fast_info_value(fast_info, "previous_close", "previousClose"))
            if current_price is None:
                hist = ticker.history(period="5d", interval="1d")
                if hist.empty:
                    return None
                current_price = _safe_float(hist["Close"].iloc[-1])
                previous_close = previous_close or _safe_float(hist["Close"].iloc[-2] if len(hist) > 1 else None)
            change = round(current_price - previous_close, 6) if current_price is not None and previous_close else None
            return {
                "current_price": current_price,
                "change": change,
                "change_percent": round((change / previous_close) * 100, 6) if change is not None and previous_close else None,
                "52_week_high": _safe_float(_first_fast_info_value(fast_info, "year_high", "yearHigh")),
                "52_week_low": _safe_float(_first_fast_info_value(fast_info, "year_low", "yearLow")),
                "timestamp": _now_iso(),
            }
        except Exception:
            return None


def _normalize_symbol(symbol: str) -> str:
    symbol = _clean_symbol(symbol)
    stock = StockDataService.INDIAN_STOCKS.get(symbol)
    if stock:
        return stock[0]
    return symbol
