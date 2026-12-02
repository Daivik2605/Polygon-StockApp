# Stock Explorer: Massive (Polygon.io) + Streamlit

A Streamlit app that pulls US stock data from the Massive API (Polygon.io rebranded as Massive) and turns it into a quick company, price and risk/return view.

> Started from Polygon's official [Streamlit tutorial](https://polygon.io/blog/build-a-stock-app-with-polygon-io-and-streamlit), then debugged, secured and extended. The sections below explain what I changed and why.

_[Screenshot: `docs/screenshot.png`]_

---

## What it does

Enter a ticker (e.g. `AAPL`) and your own API key in the sidebar, then pick one of three views:

| Button | What you get | Data source |
|---|---|---|
| **Get Details** | Company name, market cap, homepage, plus the latest quarter's revenue, net income, diluted EPS, net margin and gross margin | Ticker details + `income-statements` endpoints |
| **Get Quote** | Previous trading day's open, high, low, close and volume | Previous-close endpoint |
| **Get Historical** | Daily price history with risk/return metrics, 50/200-day moving averages and a drawdown chart | Daily aggregates endpoint |

## The metrics, and why each one is there

| Metric | Formula | What it tells you |
|---|---|---|
| Total return | last close ÷ first close − 1 | How much the price moved over the whole window |
| CAGR | (1 + total return)^(1 / years) − 1 | The same move expressed as a yearly rate, so windows of different lengths can be compared |
| Annualised volatility | std(daily returns) × √252 | How bumpy the ride was. √252 scales daily variation to a year (about 252 trading days) |
| Max drawdown | min(close ÷ running peak − 1) | The worst fall from a previous high: the pain an investor would actually have felt |
| 50 / 200-day moving averages | rolling mean of close | Short- vs long-term trend |
| Net / gross margin | net income ÷ revenue, gross profit ÷ revenue | How much of each sales dollar becomes profit |

`years` is calculated from the actual first and last dates returned (days ÷ 365.25), not assumed. That matters because the free plan returns less history than the app requests.

---

## What I changed beyond the tutorial

Each change started as a real problem I hit.

### 1. The API key was leaking onto the screen
**Problem:** The key was sent as a URL query parameter (`?apiKey=...`). When a request failed, `st.exception(e)` printed the full error, URL included, so the key appeared in the app.
**Fix:** The key now travels in the `Authorization: Bearer` header. Raw exceptions are never shown to users.
**Why:** URLs get copied into error messages, logs and browser history. Secrets don't belong in them.

### 2. Errors were raw tracebacks
**Problem:** Every failure showed a Python traceback, which is unsafe and useless to a user.
**Fix:** One helper, `show_friendly_error()`, used by all three buttons. It maps each failure to one plain sentence:

| Situation | Status | Message |
|---|---|---|
| Wrong API key | 401 | Key was rejected |
| Plan doesn't include the data | 403 | Not included in your plan |
| Unknown ticker | 404 | No data found |
| Too many requests | 429 | Wait a minute and retry (financials call only; the polygon client retries 429s itself and then falls through to the generic message) |
| Anything else | – | Generic retry message |

The real error type is still printed to the terminal for debugging. Neither output contains the key.

**Design trade-off:** The `polygon` client library discards the HTTP status code and raises a `BadResponse` containing only the response text. So for those calls I match on the API's status word (`NOT_FOUND`), which is stable, and only fall back to message text (`Unknown API Key`) where the status word (`ERROR`) is too generic to identify the case. If that text ever changes, the app degrades to the generic message rather than crashing or leaking.

### 3. Charts and tables crashed after a fresh install
**Problem:** `requirements.txt` only set minimum versions, so pip installed the newest pyarrow (needs NumPy 2) next to NumPy 1.26. Every `st.dataframe` and chart failed with an `ImportError`, while plain text still worked.
**How I found it:** Everything up to the first DataFrame rendered, so the failure was in display code, not the API. The terminal log confirmed the version clash.
**Fix:** Upgraded Streamlit and NumPy together and pinned exact versions with `pip freeze`. `setuptools<81` is pinned separately, because the polygon client still imports `pkg_resources`.

### 4. Financials endpoint was retired
**Problem:** The tutorial used `/vX/reference/financials`, which now returns 404 for every ticker.
**Fix:** Migrated to `/stocks/financials/v1/income-statements` (`tickers`, `timeframe=quarterly`, `sort=period_end.desc`, `limit=1`). The new response has flat fields (`revenue`, `consolidated_net_income_loss`, ...) instead of nested `{value, unit, label}` objects, so the old unwrapping helper was removed.

### 5. Empty results crashed Get Quote
**Problem:** An unknown ticker returns an empty list, which becomes a DataFrame with no columns, so selecting columns raised a `KeyError`.
**Fix:** Check for an empty result before building the table, as Get Historical already did.

---

## Limitations (known and deliberate)

- **Financials need a paid Massive plan.** On a free key the endpoint returns 403 and the app says so. The parsing follows the documented response format but hasn't been tested against a paid account.
- **History is shorter than requested.** The app asks for 5 years. The free plan returns about 2, so CAGR and the other metrics cover that shorter window, and the date range is shown above the metrics.
- **Prices are split-adjusted but not dividend-adjusted**, so total return understates what a shareholder actually earned.
- **Error matching relies on API wording** for a couple of cases (see trade-off above).
- **One ticker at a time.**

## What I'd do next

- Verify the metrics against an independent source (Yahoo Finance, or the company's 10-Q for financials) and document any differences
- Pull financials from SEC EDGAR's free API so they work without a paid plan
- Side-by-side comparison of two tickers
- Deploy on Streamlit Community Cloud, with each user entering their own key

---

## Run it locally

Requires Python 3.12.

```bash
git clone https://github.com/Daivik2605/Polygon-StockApp.git
cd Polygon-StockApp
python3 -m venv venv && source venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run main.py
```

Enter your Massive / Polygon.io API key in the sidebar. The key is only held in memory for your session and is never saved or displayed.

## Tech

Python · Streamlit · pandas · NumPy · requests · Massive (Polygon.io) REST API

MIT License
