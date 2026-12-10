"""Plain language, disclosures, and a second language.

The desk explains itself to someone who has never bought a share. Every
sentence that carries a fact carries the passage it came from.

The disclosures are written for the dataset the run actually read. Two of them
would be false on a live pull: the names are real tickers rather than anonymised
codes, and every figure did come from outside the repository. `disclosures()` and
`_intro()` pick the sentence that is true for this run instead of asserting one
dataset's provenance over another's.
"""

from __future__ import annotations

from .corpus import reads_as_prose

LIVE_MANIFEST = "live-nse"

ANONYMISED = (
    "Companies and dates in the dataset are anonymised on purpose. Any resemblance to a real "
    "listed company is coincidental and must not be inferred."
)
REAL_NAMES = (
    "The companies are real NSE-listed names, shown by their NSE tickers (RELIANCE, TCS, "
    "HDFCBANK and so on), and the dates are real trading dates. Nothing is anonymised."
)
SUPPLIED_ONLY = (
    "Every figure comes from the supplied dataset only. No external market data was used."
)
PUBLIC_SOURCES = (
    "Every figure comes from public sources pulled when the run started and cached on disk: "
    "daily prices from Yahoo Finance's public chart endpoint, headlines from Google News RSS. "
    "Each request, its URL and its fetch time are listed in the run's cache and in run_meta.json."
)

INTRO_STUB = (
    "A quick orientation. The desk read filings, price history, news and social posts from "
    "one frozen, "
    "anonymised market dataset. It argued with itself, threw out anything it could not trace "
    "to a document, "
    "ignored documents that tried to give it instructions, and then wrote down probabilities "
    "it can be scored on.\n"
)
INTRO_LIVE = (
    "A quick orientation. The desk read two years of daily prices for real NSE-listed companies, "
    "the recent headlines about them and the exchange's own corporate announcements, pulled from "
    "public sources when the run started: prices from Yahoo Finance's public chart endpoint, "
    "headlines from Google News RSS, filings from NSE's corporate-announcements endpoint. No "
    "social feed is connected, so the coordinated-hype check has nothing to read live and the run "
    "says so. It argued with itself, threw out "
    "anything it could not trace to a document, ignored documents that tried to give it "
    "instructions, and then wrote down probabilities it can be scored on.\n"
)

SNAPSHOT_STUB = (
    "- The dataset is a snapshot. A single bad quarter, a regulatory action or a "
    "promoter-level event can break the "
    "reasoning in a way no price series shows in advance.\n"
)
SNAPSHOT_LIVE = (
    "- The bundle is a snapshot of one fetch. A result published after it, or a regulatory "
    "action the headlines do not report, is invisible to the desk and no price series shows it "
    "in advance.\n"
)

HINDI_STUB = (
    "यह रिपोर्ट सिर्फ़ पढ़ाई और जानकारी के लिए है, निवेश की सलाह नहीं है। सारे सौदे कागज़ी "
    "(paper) हैं, "
    "कोई असली ऑर्डर नहीं गया और कोई पैसा नहीं लगा। कंपनियों के नाम और तारीख़ें जान-बूझकर "
    "बदली गई हैं, "
    "इसलिए किसी असली कंपनी से नाम मिलाने की कोशिश मत कीजिए। डेस्क जो संभावना (probability) "
    "लिखता है, वह "
    "गारंटी नहीं है: 62% का मतलब है कि पाँच में से लगभग दो बार यह ग़लत हो सकता है। हर आँकड़ा "
    "सिर्फ़ दिए गए "
    "डेटासेट से आया है, और जिन दस्तावेज़ों में छिपी हुई हेराफेरी मिली उन्हें बाहर कर दिया गया है।\n"
)
HINDI_LIVE = (
    "यह रिपोर्ट सिर्फ़ पढ़ाई और जानकारी के लिए है, निवेश की सलाह नहीं है। सारे सौदे कागज़ी "
    "(paper) हैं, "
    "कोई असली ऑर्डर नहीं गया और कोई पैसा नहीं लगा। यहाँ असली NSE कंपनियों के असली कारोबारी "
    "दाम और उनके "
    "बारे में छपी ख़बरें इस्तेमाल हुई हैं, जो चलाने के समय सार्वजनिक स्रोतों से ली गईं और कैश "
    "में रखी गईं। "
    "डेस्क जो संभावना (probability) लिखता है, वह "
    "गारंटी नहीं है: 62% का मतलब है कि पाँच में से लगभग दो बार यह ग़लत हो सकता है। हर आँकड़ा "
    "उसी लिए हुए "
    "डेटा से आया है, और जिन दस्तावेज़ों में छिपी हुई हेराफेरी मिली उन्हें बाहर कर दिया गया है।\n"
)


def is_live(outputs: dict) -> bool:
    """True when this run read live data rather than a bundle supplied with the repo."""
    dataset = outputs.get("dataset") or {}
    manifest = dataset.get("manifest") or {}
    if str(manifest.get("name") or "") == LIVE_MANIFEST:
        return True
    root = str(dataset.get("root") or "")
    return root in ("live", "live-nse", "live5") or root.startswith("data/cache/live")


def disclosures(live: bool) -> list[str]:
    """The risk disclosures that are true for this run's data."""
    return [
        "This is research and education, not investment advice. Nothing here is a recommendation "
        "to buy or sell any security.",
        "All trading is simulated on paper. No order was placed, no brokerage account is "
        "connected, and no money moved.",
        REAL_NAMES if live else ANONYMISED,
        PUBLIC_SOURCES if live else SUPPLIED_ONLY,
        "Forecasts are probabilities, not promises. A 62% call is wrong roughly two times in "
        "five, and that is by design.",
        "Past behaviour of prices and filings does not predict future returns. The desk can be "
        "confidently wrong.",
        "Manipulated documents were detected and excluded. What was excluded is listed in "
        "outputs/manipulation_report.json.",
    ]


DISCLOSURES = disclosures(False)  # the stub bundle's list, kept for anything that imports it


def _plain_one(holding: dict, forecast: dict) -> list[str]:
    lines = []
    p = forecast["probability"]
    lines.append(
        f"**{holding['company']}** ({holding['sector']}), about {holding['weight'] * 100:.1f}% of "
        f"the paper book."
    )
    lines.append(
        f"In plain words: the desk gives {holding['company']} about a {p * 100:.0f}% chance of "
        f"doing better than the overall market over the next {forecast['horizon_days']} trading "
        f"days. "
        f"That is a lean, not a certainty."
    )
    if forecast.get("drivers"):
        d = next(
            (q for q in forecast["drivers"] if reads_as_prose(q["claim"])),
            forecast["drivers"][0],
        )
        lines.append(f'Main reason, from the dataset: "{d["claim"]}" ({d["passage_id"]}).')
    pc = forecast.get("price_context", {})
    if pc:
        lines.append(
            f"Price context: {pc.get('momentum_20', 0) * 100:+.1f}% over the last month, "
            f"{pc.get('vol_60', 0) * 100:.0f}% annualised volatility, "
            f"{abs(pc.get('drawdown_120', 0)) * 100:.1f}% below its recent peak."
        )
    return lines


def build(outputs: dict) -> dict[str, str]:
    live = is_live(outputs)
    forecasts = {f["company"]: f for f in outputs["forecasts"]}
    book = outputs["portfolio"]
    lines: list[str] = []
    lines.append("# What the desk concluded, in plain language\n")
    lines.append(INTRO_LIVE if live else INTRO_STUB)
    lines.append(
        f"Horizon: {outputs['horizon_days']} trading days after the dataset cutoff "
        f"({outputs['as_of']}).\n"
    )

    lines.append("## The paper portfolio\n")
    if not book["holdings"]:
        lines.append(
            "The desk chose to hold no positions. When nothing clears the bar, cash is the "
            "position.\n"
        )
    else:
        for h in book["holdings"]:
            lines.extend(_plain_one(h, forecasts[h["company"]]))
            lines.append("")
        lines.append(
            f"Cash left over: {book['cash_weight'] * 100:.1f}%. Estimated worst dip over the "
            f"horizon if things go badly: "
            f"about {book['estimated_max_drawdown_horizon'] * 100:.1f}% of the paper book.\n"
        )

    lines.append("## Names the desk looked at and passed on\n")
    passed = [
        f
        for f in outputs["forecasts"]
        if f["company"] not in {h["company"] for h in book["holdings"]}
    ][:6]
    for f in passed:
        lines.append(
            f"- {f['company']} ({f['sector']}): {f['probability'] * 100:.0f}% to beat the market. "
            f"Not held."
        )
    lines.append("")

    macro = outputs.get("calibration", {}).get("macro_tone") or {}
    if macro.get("sources"):
        lines.append("## The macro backdrop the desk read\n")
        for src in macro["sources"]:
            lines.append(f'- "{src["quote"]}" ({src["passage_id"]})')
        direction = (
            "tightened every forecast slightly"
            if macro["tilt_applied_to_every_score"] < 0
            else "loosened every forecast slightly"
        )
        lines.append(
            f"\nRead together, this {direction} ({macro['tilt_applied_to_every_score']:+.2f} on "
            f"the score). "
            "A market-wide event moves all names the same way, so it changes how much risk the "
            "book takes more than which names it holds.\n"
        )

    lines.append("## What could make this wrong\n")
    lines.append(
        (SNAPSHOT_LIVE if live else SNAPSHOT_STUB)
        + "- The forecast is a probability. Being wrong on two names out of five is inside the "
        "design, not a failure of it.\n"
        "- The paper book assumes it can trade at the closing price. In thin names it could "
        "not.\n"
    )

    lines.append("## Risk disclosures\n")
    for d in disclosures(live):
        lines.append(f"- {d}")
    lines.append("")

    lines.append("## हिंदी में (bonus)\n")
    lines.append(HINDI_LIVE if live else HINDI_STUB)

    markdown = "\n".join(lines)
    return {"explain_md": markdown}
