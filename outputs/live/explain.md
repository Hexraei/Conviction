# What the desk concluded, in plain language

A quick orientation. The desk read two years of daily prices for real NSE-listed companies, the recent headlines about them and the exchange's own corporate announcements, pulled from public sources when the run started: prices from Yahoo Finance's public chart endpoint, headlines from Google News RSS, filings from NSE's corporate-announcements endpoint. No social feed is connected, so the coordinated-hype check has nothing to read live and the run says so. It argued with itself, threw out anything it could not trace to a document, ignored documents that tried to give it instructions, and then wrote down probabilities it can be scored on.

Horizon: 20 trading days after the dataset cutoff (2026-12-08).

## The paper portfolio

**HINDUNILVR** (Consumer Staples), about 8.0% of the paper book.
In plain words: the desk gives HINDUNILVR about a 59% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "EBITDA Margin at 22.6% was within the guided range." (HINDUNILVR-NSE-51#p14).
Price context: +12.8% over the last month, 26% annualised volatility, 0.0% below its recent peak.

**SBIN** (Financials), about 7.3% of the paper book.
In plain words: the desk gives SBIN about a 57% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "Despite these external challenges, the Indian economy has continued to demonstrate remarkable resilience, supported by strong domestic demand, healthy investment activity, robust services growth and a well-capitalized banking system." (SBIN-NSE-106#p9).
Price context: +10.3% over the last month, 24% annualised volatility, 3.6% below its recent peak.

**HDFCBANK** (Financials), about 7.3% of the paper book.
In plain words: the desk gives HDFCBANK about a 57% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "The growth rate is better than the system growth rate yet again." (HDFCBANK-NSE-41#p13).
Price context: +10.5% over the last month, 26% annualised volatility, 0.4% below its recent peak.

**LT** (Industrials), about 8.0% of the paper book.
In plain words: the desk gives LT about a 50% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "For the half-year ended September 30, 2026, consolidated revenue at ₹ 146,692 crore registered a y-o-y growth of 11%." (LT-NSE-129#p15).
Price context: +1.0% over the last month, 21% annualised volatility, 1.3% below its recent peak.

**DRREDDY** (Health Care), about 6.1% of the paper book.
In plain words: the desk gives DRREDDY about a 48% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "The business reported a revenue decline of 5.6% and an EBITDA margin of 12.5% for the quarter, reflecting the impact of lower lenalidomide revenues, which contributed to the corresponding period last year, as well as a provision of ₹240 crores for inventory and other costs associated with the recent semaglutide API related challenges." (DRREDDY-NSE-71#p13).
Price context: +5.4% over the last month, 24% annualised volatility, 0.0% below its recent peak.

**ICICIBANK** (Financials), about 5.1% of the paper book.
In plain words: the desk gives ICICIBANK about a 48% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "The aforesaid SCN includes a Goods and Services Tax (GST) demand amounting to ₹ 16,75,96,536/- (Tax ₹ 9,30,73,770/- ; interest ₹ 6,52,15,388/- and penalty ₹ 93,07,378/-) on services provided by the Bank to customers maintaining specified minimum balances in their accounts." (ICICIBANK-NSE-104#p1).
Price context: +6.1% over the last month, 28% annualised volatility, 1.1% below its recent peak.

**AXISBANK** (Financials), about 5.1% of the paper book.
In plain words: the desk gives AXISBANK about a 48% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "In this regard, please note that SEBI has now passed a Final Order dated October 28, 2026 (“Final Order”) issuing a regulatory censure against ACL." (AXISBANK-NSE-162#p2).
Price context: +7.9% over the last month, 28% annualised volatility, 1.9% below its recent peak.

**HCLTECH** (Information Technology), about 4.5% of the paper book.
In plain words: the desk gives HCLTECH about a 48% chance of doing better than the overall market over the next 20 trading days. That is a lean, not a certainty.
Main reason, from the dataset: "(3) Strategy blind spot, where firms track AI adoption but fail to measure its impact on growth, revenue and clients." (HCLTECH-NSE-158#p6).
Price context: +8.0% over the last month, 36% annualised volatility, 0.0% below its recent peak.

Cash left over: 48.4%. Estimated worst dip over the horizon if things go badly: about 7.4% of the paper book.

## Names the desk looked at and passed on

- ITC (Consumer Staples): 46% to beat the market. Not held.
- MARUTI (Consumer Discretionary): 46% to beat the market. Not held.
- TCS (Information Technology): 45% to beat the market. Not held.
- INFY (Information Technology): 45% to beat the market. Not held.
- ULTRACEMCO (Materials): 43% to beat the market. Not held.
- WIPRO (Information Technology): 42% to beat the market. Not held.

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

यह रिपोर्ट सिर्फ़ पढ़ाई और जानकारी के लिए है, निवेश की सलाह नहीं। सारे सौदे कागज़ी (paper) हैं: कोई असली ऑर्डर नहीं गया और कोई पैसा नहीं लगा। यह अनुमान 8 दिसंबर 2026 के डेटा के बाद के 20 कारोबारी दिनों के लिए है। डेस्क ने 25 नामों को आँका और उनमें से 8 को अपनी किताब में रखा। सबसे भरोसेमंद होल्डिंग HINDUNILVR है: डेस्क मानता है कि बाज़ार से बेहतर करने की इसकी संभावना (probability) 59% है। कुल 3231 दस्तावेज़ पढ़े गए। इनमें से किसी को हेराफेरी के कारण पूरी तरह बाहर नहीं करना पड़ा। यहाँ असली NSE कंपनियों के असली कारोबारी भाव और उनके बारे में छपी ख़बरें इस्तेमाल हुई हैं, जो चलाने के समय सार्वजनिक स्रोतों से ली गईं। डेस्क जो संभावना (probability) लिखता है, वह गारंटी नहीं है: 59% का मतलब यह नहीं कि बात पक्की है, ऐसा अनुमान पाँच में से लगभग 2 बार ग़लत हो सकता है।

## தமிழில் (bonus)

இந்த அறிக்கை படிப்பதற்கும் தகவலுக்கும் மட்டுமே; இது முதலீட்டு ஆலோசனை அல்ல. எல்லா வணிகமும் காகிதத்தில் (paper) மட்டுமே: உண்மையான ஆர்டர் எதுவும் போகவில்லை, பணம் எதுவும் முதலீடாகவில்லை. இந்த மதிப்பீடு 8 டிசம்பர் 2026 தரவுக்குப் பிறகு வரும் 20 வர்த்தக நாட்களுக்கானது. டெஸ்க் 25 நிறுவனங்களை மதிப்பீடு செய்தது; அவற்றில் 8ஐ மட்டும் தன் காகிதக் கணக்கில் வைத்திருக்கிறது. அதிக நம்பிக்கையான பங்கு HINDUNILVR: சந்தையை விட சிறப்பாகச் செய்யும் வாய்ப்பு (probability) 59% என்று டெஸ்க் கணக்கிடுகிறது. மொத்தம் 3231 ஆவணங்கள் படிக்கப்பட்டன. அவற்றில் எதையும் செயற்கையாகத் திருத்தப்பட்ட ஆவணம் என்பதற்காக முழுமையாக விலக்க வேண்டியிருக்கவில்லை. இங்கே உண்மையான NSE நிறுவனங்களின் உண்மையான வர்த்தக விலைகளும், அவற்றைப் பற்றிய செய்திகளும் பயன்படுத்தப்பட்டுள்ளன; இவை இயக்கிய நேரத்தில் பொதுவான ஆதாரங்களில் இருந்து எடுக்கப்பட்டவை. டெஸ்க் சொல்லும் probability உறுதிமொழி அல்ல: 59% என்றால் அது நிச்சயம் நடக்கும் என்று அர்த்தமல்ல; இது போன்ற மதிப்பீடு ஐந்தில் ஏறக்குறைய 2 முறை தவறாகலாம்.
