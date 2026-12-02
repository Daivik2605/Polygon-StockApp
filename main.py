import numpy as np
import pandas as pd
import requests
import streamlit as st
from polygon import RESTClient
from polygon.exceptions import BadResponse
st.title("Stock Explorer: Polygon.io + Streamlit")

# --- Inputs ---
symbol = st.text_input("Enter a stock symbol", "AAPL").strip().upper()

with st.sidebar:
    st.write("Enter your Polygon API Key")
    polygon_api_key = st.text_input("API Key", type="password").strip()

client = RESTClient(polygon_api_key) if polygon_api_key else None
if not client:
    st.warning("Please enter your API key in the sidebar to use the app.")


def fmt_money(x):
    if x is None:
        return "N/A"
    for div, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(x) >= div:
            return f"${x / div:,.2f}{suffix}"
    return f"${x:,.0f}"

def show_friendly_error(e):
    print(f"{type(e).__name__}: {e}")
    status = None
    if isinstance(e, requests.HTTPError) and e.response is not None:
        status = e.response.status_code
    elif isinstance(e, BadResponse) and "Unknown API Key" in str(e):
        status = 401
    elif (
        isinstance(e, BadResponse) and "NOT_FOUND" in str(e)
    ):
        status = 404

    if status == 401:
        st.error("Your API key was rejected. Check it in the sidebar.")
    elif status == 403:
        st.error("Financial data isn't included in your Massive plan.")
    elif status == 404:
        st.error("No data found for this symbol.")
    elif status == 429:
        st.error("Rate limit hit. Wait a minute and try again.")
    else:
        st.error("Something went wrong. Please try again.")
col1, col2, col3 = st.columns(3)

# --- Company details + latest reported financials ---
if col1.button("Get Details"):
    if not client or not symbol:
        st.error("Missing API key or symbol.")
    else:
        try:
            details = client.get_ticker_details(symbol)
            st.subheader("Company Details")
            st.write(f"**Ticker:** {details.ticker}")
            st.write(f"**Name:** {details.name}")
            st.write(f"**Market Cap:** {fmt_money(details.market_cap)}")
            st.write(f"**Homepage:** {details.homepage_url or 'N/A'}")

            # Latest filing from the financials endpoint. The key goes in headers, not in the URL string.
            response = requests.get(
                "https://api.polygon.io/stocks/financials/v1/income-statements",
                params={"tickers": symbol, "limit": 1, "timeframe": "quarterly", "sort": "period_end.desc"},
                headers={"Authorization": f"Bearer {polygon_api_key}"},
                timeout=20,
            )
            response.raise_for_status()
            results = response.json().get("results", [])

            if results:
                filing = results[0]
                revenue = filing.get("revenue")
                net_income = filing.get("consolidated_net_income_loss")
                gross_profit = filing.get("gross_profit")
                eps = filing.get("diluted_earnings_per_share")

                st.subheader(f"Latest Reported Financials ({filing.get('fiscal_quarter', '')} {filing.get('fiscal_year', '')})")
                a, b, c = st.columns(3)
                a.metric("Revenue", fmt_money(revenue))
                b.metric("Net Income", fmt_money(net_income))
                c.metric("Diluted EPS", f"${eps:,.2f}" if eps is not None else "N/A")

                d, col_e, _ = st.columns(3)
                d.metric("Net Margin", f"{net_income / revenue:.1%}" if revenue and net_income is not None else "N/A")
                col_e.metric("Gross Margin", f"{gross_profit / revenue:.1%}" if revenue and gross_profit is not None else "N/A")

                with st.expander("Full income statement"):
                    st.dataframe(pd.DataFrame([filing]), width="stretch")
            else:
                st.info("No financial data available for this symbol.")
        except Exception as e:
            show_friendly_error(e)

# --- Previous close ---
if col2.button("Get Quote"):
    if not client or not symbol:
        st.error("Missing API key or symbol.")
    else:
        try:
            aggs = client.get_previous_close_agg(symbol)
            if not aggs:
                st.info("No quote data found for this symbol.")
                st.stop()
            st.subheader("Previous Close")
            df_quote = pd.DataFrame([agg.__dict__ for agg in aggs])
            st.dataframe(df_quote[["ticker", "open", "high", "low", "close", "volume"]])
        except Exception as e:
            show_friendly_error(e)

# --- 5-year history + simple risk/return analysis ---
if col3.button("Get Historical"):
    if not client or not symbol:
        st.error("Missing API key or symbol.")
    else:
        try:
            now = pd.Timestamp.now()
            end_date = now.strftime("%Y-%m-%d")
            start_date = (now - pd.DateOffset(years=5)).strftime("%Y-%m-%d")
            bars = list(client.list_aggs(ticker=symbol, multiplier=1, timespan="day",
                                         from_=start_date, to=end_date, limit=50000))
            if not bars:
                st.info("No price history returned (your Polygon plan may limit history).")
                st.stop()

            df = pd.DataFrame([b.__dict__ for b in bars])
            df["date"] = pd.to_datetime(df["timestamp"], unit="ms")
            df = df.sort_values("date").set_index("date")

            # Analysis
            daily_ret = df["close"].pct_change()
            years = (df.index[-1] - df.index[0]).days / 365.25
            total_return = df["close"].iloc[-1] / df["close"].iloc[0] - 1
            cagr = (1 + total_return) ** (1 / years) - 1 if years > 0 else np.nan
            volatility = daily_ret.std() * np.sqrt(252)               # annualised
            drawdown = df["close"] / df["close"].cummax() - 1
            max_dd = drawdown.min()

            st.subheader(f"📈 {symbol}: {df.index[0]:%b %Y} to {df.index[-1]:%b %Y}")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Return", f"{total_return:.1%}")
            m2.metric("Annual Growth (CAGR)", f"{cagr:.1%}")
            m3.metric("Annual Volatility", f"{volatility:.1%}")
            m4.metric("Max Drawdown", f"{max_dd:.1%}")

            df["50-day MA"] = df["close"].rolling(50).mean()
            df["200-day MA"] = df["close"].rolling(200).mean()
            st.line_chart(df[["close", "50-day MA", "200-day MA"]])

            st.caption("Drawdown: how far the price was below its previous peak")
            st.area_chart(drawdown.rename("drawdown"))

            with st.expander("Daily data"):
                st.dataframe(df[["open", "high", "low", "close", "volume"]], width="stretch")
        except Exception as e:
            show_friendly_error(e)
