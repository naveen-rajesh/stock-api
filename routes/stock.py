"""Stock data routes."""

from fastapi import APIRouter, Query, HTTPException
from starlette.concurrency import run_in_threadpool
from services.stockdata import StockDataService

router = APIRouter(prefix="/stock", tags=["Stock"])

@router.get("/history")
async def get_stock_history_by_query(
    symbol: str = Query(..., min_length=1, description="Stock symbol, for example AAPL or RELIANCE"),
    days: int = Query(30, ge=1, le=365, description="Number of days of history")
):
    """Get OHLCV historical data for a stock using query parameters"""
    return await get_stock_history(symbol, days)

@router.get("/quotes")
async def get_batch_quotes(
    symbols: str = Query(..., description="Comma-separated symbols, for example AAPL,MSFT,RELIANCE")
):
    """Get fast quotes for multiple symbols in one request."""
    symbol_list = [symbol.strip() for symbol in symbols.split(",") if symbol.strip()]
    if not symbol_list:
        raise HTTPException(status_code=400, detail="At least one symbol is required")

    try:
        data = await run_in_threadpool(StockDataService.get_batch_quotes, symbol_list)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "success": True,
        "requested": len(symbol_list),
        "count": len(data["quotes"]),
        "missing": data["missing"],
        "data": data["quotes"],
    }

@router.get("/{symbol}")
async def get_stock(symbol: str):
    """Get current price and basic info for a stock"""
    try:
        data = await run_in_threadpool(StockDataService.get_stock_price, symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail=f"Stock {symbol} not found")
    return {"success": True, "data": data}

@router.get("/{symbol}/history")
async def get_stock_history(
    symbol: str,
    days: int = Query(30, ge=1, le=365, description="Number of days of history")
):
    """Get OHLCV historical data for a stock"""
    try:
        data = await run_in_threadpool(StockDataService.get_stock_history, symbol, days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail=f"Could not fetch history for {symbol}")
    return {
        "success": True,
        "symbol": symbol,
        "days": days,
        "count": len(data),
        "data": data
    }

@router.get("/{symbol}/info")
async def get_stock_info(symbol: str):
    """Get detailed stock information (P/E, market cap, EPS, etc.)"""
    try:
        data = await run_in_threadpool(StockDataService.get_stock_info, symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=404, detail=f"Stock {symbol} not found")
    return {"success": True, "data": data}
