"""NSE ticker universe and the default live5 bundle symbols."""
from __future__ import annotations

from typing import List, Tuple

# symbol, search name, sector. Sector labels are maintained here, not fetched,
# because Yahoo's sector endpoint now needs a crumb/cookie handshake.
UNIVERSE: List[Tuple[str, str, str]] = [
    ("RELIANCE", "Reliance Industries", "Energy"),
    ("ONGC", "ONGC", "Energy"),
    ("COALINDIA", "Coal India", "Energy"),
    ("TCS", "Tata Consultancy Services", "Information Technology"),
    ("INFY", "Infosys", "Information Technology"),
    ("HCLTECH", "HCL Technologies", "Information Technology"),
    ("WIPRO", "Wipro", "Information Technology"),
    ("HDFCBANK", "HDFC Bank", "Financials"),
    ("ICICIBANK", "ICICI Bank", "Financials"),
    ("SBIN", "State Bank of India", "Financials"),
    ("AXISBANK", "Axis Bank", "Financials"),
    ("BAJFINANCE", "Bajaj Finance", "Financials"),
    ("ITC", "ITC", "Consumer Staples"),
    ("HINDUNILVR", "Hindustan Unilever", "Consumer Staples"),
    ("LT", "Larsen Toubro", "Industrials"),
    ("BHARTIARTL", "Bharti Airtel", "Telecom"),
    ("MARUTI", "Maruti Suzuki", "Consumer Discretionary"),
    ("TATAMOTORS", "Tata Motors", "Consumer Discretionary"),
    ("SUNPHARMA", "Sun Pharmaceutical", "Health Care"),
    ("DRREDDY", "Dr Reddys Laboratories", "Health Care"),
    ("TATASTEEL", "Tata Steel", "Materials"),
    ("JSWSTEEL", "JSW Steel", "Materials"),
    ("ULTRACEMCO", "UltraTech Cement", "Materials"),
    ("NTPC", "NTPC", "Utilities"),
    ("POWERGRID", "Power Grid Corporation", "Utilities"),
]

# Five large caps from five sectors: the default `live5` bundle. Small on purpose: six price
# requests and eight news requests, which a rate-limited endpoint can still serve.
FIVE = ("RELIANCE", "TCS", "HDFCBANK", "ITC", "LT")