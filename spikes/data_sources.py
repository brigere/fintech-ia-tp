"""Task 2 spike (throwaway): what does yfinance return? Finnhub part pending a key.

Run: uv run --with yfinance python spikes/data_sources.py
"""

import yfinance as yf

for symbol in ["AAPL", "NVDA", "INTC", "KO", "TSLA", "ZZZZQ"]:
    ticker = yf.Ticker(symbol)
    history = ticker.history(period="1y", auto_adjust=False)
    if history.empty:
        print(f"\n{symbol}: no history")
        continue
    info = ticker.info
    print(f"\n{symbol}: {len(history)} sessions, last {history.index[-1].date()} "
          f"close {history['Close'].iloc[-1]:.2f}, P/E {info.get('trailingPE')}, "
          f"target {info.get('targetMeanPrice')}, columns {list(history.columns)}")
    for item in ticker.news[:6]:
        content = item.get("content", item)
        print("   ", str(content.get("pubDate"))[:10], content.get("title"))
