"""Daily candles from London Strategic Edge for the academy notebooks."""

import io
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

_EXPORT_URL = "https://download.londonstrategicedge.com/v3/export"
_TRANSIENT_STATUS = {500, 502, 503, 504}
_RETRY_429 = ("connections-exhausted", "exports-busy")
_NO_RETRY = ("allowance-exhausted", "rows-exhausted", "export-too-wide")
_MISSING_SYMBOL = ("symbol-unknown", "pair-unknown", "data-unavailable")

# Yahoo suffixes used in these notebooks. The HTTP API wants the bare symbol.
_SUFFIX_MARKETS = {
    "L": "uk_stocks",
    "DE": "eu_stocks",
    "PA": "eu_stocks",
    "MC": "eu_stocks",
}
# ^GDAXI is the DAX performance index, so it uses the total-return series.
_INDEX_SYMBOLS = {
    "DJI": "DJI",
    "GDAXI": "BDE40N",
    "STOXX50E": "BEZ50P",
}


def _require_key():
    api_key = os.environ.get("LSE_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "LSE_KEY is not set. Export it before downloading equity data."
        )
    return api_key


def _short(detail):
    text = " ".join((detail or "").split())
    if len(text) > 400:
        return text[:400] + "..."
    return text


def market_and_symbol(ticker):
    """Yahoo ticker to a London Strategic Edge market folder and symbol."""
    symbol = str(ticker).strip().upper()
    if symbol.startswith("^"):
        mapped = _INDEX_SYMBOLS.get(symbol[1:])
        if not mapped:
            raise ValueError(f"Ticker {ticker!r} is not a London Strategic Edge symbol.")
        return "indices", mapped
    if "." in symbol:
        base, _, suffix = symbol.rpartition(".")
        market = _SUFFIX_MARKETS.get(suffix)
        if not base or market is None:
            raise ValueError(f"Ticker {ticker!r} is not a London Strategic Edge symbol.")
        return market, base
    if not symbol:
        raise ValueError(f"Ticker {ticker!r} is not a London Strategic Edge symbol.")
    # Yahoo writes share classes as BRK-B. The catalogue writes BRK.B.
    if "-" in symbol:
        symbol = symbol.replace("-", ".")
    return "us_stocks", symbol


def _retry_delay(exc, attempt):
    header = ""
    headers = getattr(exc, "headers", None)
    if headers is not None:
        header = headers.get("Retry-After") or ""
    try:
        delay = float(header)
    except (TypeError, ValueError):
        delay = float(attempt + 1)
    if delay < 0 or delay > 30:
        return None
    return delay


def _should_retry(status, detail):
    text = detail or ""
    if any(code in text for code in _NO_RETRY):
        return False
    if status in _TRANSIENT_STATUS:
        return True
    if status == 429 and any(code in text for code in _RETRY_429):
        return True
    return status == 429 and "exhausted" not in text


def _is_missing_symbol(exc):
    text = str(exc)
    return "HTTP 404:" in text and any(code in text for code in _MISSING_SYMBOL)


def _get(query, ticker, api_key):
    """GET one export. Retry a dropped connection, not a used-up allowance."""
    last_exc = None
    url = f"{_EXPORT_URL}?{query}"
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            headers={"X-API-Key": api_key, "User-Agent": "Mozilla/5.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8-sig")
        except urllib.error.HTTPError as exc:
            try:
                detail = _short(exc.read().decode("utf-8", errors="replace"))
            except Exception:
                detail = str(exc.reason)
            if _should_retry(exc.code, detail) and attempt < 2:
                delay = _retry_delay(exc, attempt)
                if delay is not None:
                    time.sleep(delay)
                    last_exc = exc
                    continue
            raise RuntimeError(
                f"London Strategic Edge download failed for {ticker}: "
                f"HTTP {exc.code}: {detail or exc}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if attempt < 2:
                time.sleep(float(attempt + 1))
                last_exc = exc
                continue
            raise RuntimeError(
                f"London Strategic Edge download failed for {ticker}: {exc}"
            ) from exc
    raise RuntimeError(
        f"London Strategic Edge download failed for {ticker}: {last_exc}"
    )


def _candles_frame(text, ticker):
    if not str(text).strip():
        raise ValueError(f"London Strategic Edge returned an empty file for {ticker}.")
    try:
        frame = pd.read_csv(io.StringIO(text))
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        raise ValueError(
            f"London Strategic Edge candles for {ticker} were not valid CSV."
        ) from exc
    frame.columns = [str(name).strip().lower() for name in frame.columns]
    required = ("open", "high", "low", "close", "volume", "date")
    missing = [name for name in required if name not in frame.columns]
    if missing:
        raise ValueError(
            f"London Strategic Edge candles for {ticker} are missing {missing}."
        )
    if frame.empty:
        raise ValueError(f"London Strategic Edge returned no candles for {ticker}.")
    parsed = pd.to_datetime(frame["date"], errors="coerce")
    if parsed.isna().any():
        raise ValueError(
            f"London Strategic Edge candles for {ticker} have a bad date."
        )
    out = pd.DataFrame(
        {
            "Open": pd.to_numeric(frame["open"], errors="coerce").to_numpy(),
            "High": pd.to_numeric(frame["high"], errors="coerce").to_numpy(),
            "Low": pd.to_numeric(frame["low"], errors="coerce").to_numpy(),
            "Close": pd.to_numeric(frame["close"], errors="coerce").to_numpy(),
            "Volume": pd.to_numeric(frame["volume"], errors="coerce").to_numpy(),
        },
        index=pd.DatetimeIndex(parsed).astype("datetime64[s]"),
    )
    out.index.name = "Date"
    out = out[~out.index.duplicated(keep="last")].sort_index()
    values = out.to_numpy(dtype="float64").ravel()
    if values.size == 0 or any(not math.isfinite(float(value)) for value in values):
        raise ValueError(
            f"London Strategic Edge OHLC for {ticker} contains non-numeric values."
        )
    return out


def _start_day(start):
    try:
        start_ts = pd.Timestamp(start)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"START_DATE={start!r} is not a valid date.") from exc
    if pd.isna(start_ts):
        raise ValueError(f"START_DATE={start!r} is not a valid date.")
    if start_ts.tzinfo is not None:
        start_ts = start_ts.tz_convert("UTC").tz_localize(None)
    today = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()
    if start_ts.normalize() > today:
        raise ValueError(f"START_DATE={start!r} is in the future.")
    return start_ts.strftime("%Y-%m-%d")


def download_lse_daily(tickers, start):
    """Daily candles from start through today (UTC).

    One ticker returns flat Open, High, Low, Close, and Volume columns.
    More than one ticker returns a (field, ticker) MultiIndex.
    A symbol the catalogue does not list is left out. If every symbol is
    missing, this raises instead of returning an empty frame.
    """
    if isinstance(tickers, str) or not isinstance(tickers, (list, tuple)):
        raise ValueError("tickers must be a list of symbols.")
    if not tickers:
        raise ValueError("tickers is empty.")
    start_day = _start_day(start)
    end_day = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")
    api_key = _require_key()
    frames = []
    skipped = []
    for ticker in tickers:
        market, symbol = market_and_symbol(ticker)
        query = urllib.parse.urlencode(
            {
                "market": market,
                "symbol": symbol,
                "data": "candles",
                "timeframe": "1d",
                "from": start_day,
                "to": end_day,
                "format": "csv",
            }
        )
        try:
            text = _get(query, ticker, api_key)
        except RuntimeError as exc:
            if _is_missing_symbol(exc):
                detail = str(exc)
                marker = f"for {ticker}: "
                if marker in detail:
                    detail = detail.split(marker, 1)[1]
                skipped.append(f"{ticker}: {detail}")
                continue
            raise
        frame = _candles_frame(text, ticker)
        if len(tickers) > 1:
            frame.columns = pd.MultiIndex.from_product(
                [list(frame.columns), [ticker]],
                names=["Price", "Ticker"],
            )
        frames.append(frame)
    if not frames:
        detail = "; ".join(skipped) if skipped else "no candles were returned"
        raise RuntimeError(f"London Strategic Edge returned no candles. {detail}")
    if skipped:
        print("WARNING: London Strategic Edge skipped " + "; ".join(skipped))
    if len(tickers) == 1:
        return frames[0]
    combined = pd.concat(frames, axis=1).sort_index()
    combined.index.name = "Date"
    return combined
