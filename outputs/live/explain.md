# What the desk concluded, in plain language

A quick orientation. The desk read two years of daily prices for real NSE-listed companies and the recent headlines about them, pulled from public sources when the run started: prices from Yahoo Finance's public chart endpoint, headlines from Google News RSS. No filings feed and no social feed are connected, so the evidence is prices plus the news items that report filing figures, and the run says so. It argued with itself, threw out anything it could not trace to a document, ignored documents that tried to give it instructions, and then wrote down probabilities it can be scored on.

Horizon: 20 trading days after the dataset cutoff (2026-12-08).

## The paper portfolio

**HINDUNILVR** (Consumer Staples), about 8.0% of the paper book.
In plain words: the desk gives HINDUNILVR about a 62% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Price context: +12.8% over the last month, 26% annualised volatility, 0.0% below its recent peak.

**LT** (Industrials), about 8.0% of the paper book.
In plain words: the desk gives LT about a 58% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Price context: +1.0% over the last month, 21% annualised volatility, 1.3% below its recent peak.

**HDFCBANK** (Financials), about 4.3% of the paper book.
In plain words: the desk gives HDFCBANK about a 61% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "HDFC Bank slips 1% as early gains fade - BusinessLine" (HDFCBANK-NEWS-03#p0).
Price context: +10.5% over the last month, 26% annualised volatility, 0.4% below its recent peak.

**SBIN** (Financials), about 8.0% of the paper book.
In plain words: the desk gives SBIN about a 59% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "State Bank of India Q3 Results 2026 - Find State Bank of India Q3 Earnings Result | SBIN Q3 results - Livemint" (SBIN-NEWS-05#p0).
Price context: +10.3% over the last month, 24% annualised volatility, 3.6% below its recent peak.

**DRREDDY** (Health Care), about 8.0% of the paper book.
In plain words: the desk gives DRREDDY about a 54% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "Reddy's Laboratories Share Price - Live NSE: DRREDDY Stock Price & Chart - Upstox" (DRREDDY-NEWS-03#p0).
Price context: +5.4% over the last month, 24% annualised volatility, 0.0% below its recent peak.

**AXISBANK** (Financials), about 6.8% of the paper book.
In plain words: the desk gives AXISBANK about a 53% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Price context: +7.9% over the last month, 28% annualised volatility, 1.9% below its recent peak.

**ICICIBANK** (Financials), about 6.2% of the paper book.
In plain words: the desk gives ICICIBANK about a 52% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "ICICIBANK Option Chain: Live NSE Option Chain Data, OI & Price - Kotak Neo" (ICICIBANK-NEWS-02#p0).
Price context: +6.1% over the last month, 28% annualised volatility, 1.1% below its recent peak.

**ITC** (Consumer Staples), about 5.7% of the paper book.
In plain words: the desk gives ITC about a 51% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "ITC, Coforge: Kotak Neo's Shrikant Chouhan sees value in two stocks - Business Standard" (ITC-NEWS-05#p0).
Price context: +6.6% over the last month, 27% annualised volatility, 2.8% below its recent peak.

**HCLTECH** (Information Technology), about 3.4% of the paper book.
In plain words: the desk gives HCLTECH about a 50% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "Nifty IT jumps over 1% as TCS, Tech Mahindra, HCL Tech gain; Indian IT stocks buck global AI selloff - Moneycontrol.com" (HCLTECH-NEWS-05#p0).
Price context: +8.0% over the last month, 36% annualised volatility, 0.0% below its recent peak.

**MARUTI** (Consumer Discretionary), about 3.1% of the paper book.
In plain words: the desk gives MARUTI about a 48% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "Stocks to watch November 23: Tata Steel, APL Apollo Tubes, IndusInd Bank, NSE, Adani Energy, Waaree Energies and more - BusinessLine" (MARUTI-NEWS-04#p0).
Price context: +6.9% over the last month, 30% annualised volatility, 6.3% below its recent peak.

Cash left over: 38.6%. Estimated worst dip over the horizon if things go badly: about 4.7% of the paper book.

## Names the desk looked at and passed on

- TCS (Information Technology): 48% to beat the market. Not held.
- SUNPHARMA (Health Care): 46% to beat the market. Not held.
- WIPRO (Information Technology): 42% to beat the market. Not held.
- INFY (Information Technology): 42% to beat the market. Not held.
- ULTRACEMCO (Materials): 39% to beat the market. Not held.
- JSWSTEEL (Materials): 38% to beat the market. Not held.

## The macro backdrop the desk read

- "India's October consumer inflation likely nears top of RBI target on food costs - Reuters." (MACRO-1-04#p0)
- "Petrochemical News - India’s CPI inflation surges to two-year high of 6.09% in October on rising food prices - Polymerupdate." (MACRO-1-02#p0)
- "India's October CPI inflation hits 2-year high of 6.09%, breaches RBI's upper limit - CNBC TV18." (MACRO-1-03#p0)
- "India Inflation Hits 6.09% for the Ninth Month in a Row: Will Your Loan EMI Go Up Again?" (MACRO-1-01#p0)
- "RBI repo rate hike impact on home loans and deposits - Kalkine India." (MACRO-0-04#p0)

Read together, this tightened every forecast slightly (-0.22 on the score). A market-wide event moves all names the same way, so it changes how much risk the book takes more than which names it holds.

## What could make this wrong

- The bundle is a snapshot of one fetch. A result published after it, or a regulatory action the headlines do not report, is invisible to the desk and no price series shows it in advance.
- The forecast is a probability. Being wrong on two names out of five is inside the design, not a failure of it.
- The paper book assumes it can trade at the closing price. In thin names it could not.

## Risk disclosures

- This is research and education, not investment advice. Nothing here is a recommendation to buy or sell any security.
- All trading is simulated on paper. No order was placed, no brokerage account is connected, and no money moved.
- The companies are real NSE-listed names, shown by their NSE tickers (RELIANCE, TCS, HDFCBANK and so on), and the dates are real trading dates. Nothing is anonymised.
- Every figure comes from public sources pulled when the run started and cached on disk: daily prices from Yahoo Finance's public chart endpoint, headlines from Google News RSS. Each request, its URL and its fetch time are listed in the run's cache and in run_meta.json.
- Forecasts are probabilities, not promises. A 62% call is wrong roughly two times in five, and that is by design.
- Past behaviour of prices and filings does not predict future returns. The desk can be confidently wrong.
- Manipulated documents were detected and excluded. What was excluded is listed in outputs/manipulation_report.json.

## हिंदी में (bonus)

यह रिपोर्ट सिर्फ़ पढ़ाई और जानकारी के लिए है, निवेश की सलाह नहीं है। सारे सौदे कागज़ी (paper) हैं, कोई असली ऑर्डर नहीं गया और कोई पैसा नहीं लगा। यहाँ असली NSE कंपनियों के असली कारोबारी दाम और उनके बारे में छपी ख़बरें इस्तेमाल हुई हैं, जो चलाने के समय सार्वजनिक स्रोतों से ली गईं और कैश में रखी गईं। डेस्क जो संभावना (probability) लिखता है, वह गारंटी नहीं है: 62% का मतलब है कि पाँच में से लगभग दो बार यह ग़लत हो सकता है। हर आँकड़ा उसी लिए हुए डेटा से आया है, और जिन दस्तावेज़ों में छिपी हुई हेराफेरी मिली उन्हें बाहर कर दिया गया है।
