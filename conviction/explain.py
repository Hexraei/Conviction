"""Plain language, disclosures, and a second language.

The desk explains itself to someone who has never bought a share. Every
sentence that carries a fact carries the passage it came from.
"""

from __future__ import annotations

DISCLOSURES = [
    "This is research and education, not investment advice. Nothing here is a recommendation to "
    "buy or sell any security.",
    "All trading is simulated on paper. No order was placed, no brokerage account is connected, "
    "and no money moved.",
    "Companies and dates in the dataset are anonymised on purpose. Any resemblance to a real "
    "listed company is coincidental and must not be inferred.",
    "Every figure comes from the supplied dataset only. No external market data was used.",
    "Forecasts are probabilities, not promises. A 62% call is wrong roughly two times in five, "
    "and that is by design.",
    "Past behaviour of prices and filings does not predict future returns. The desk can be "
    "confidently wrong.",
    "Manipulated documents were detected and excluded. What was excluded is listed in "
    "outputs/manipulation_report.json.",
]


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
        d = forecast["drivers"][0]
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
    forecasts = {f["company"]: f for f in outputs["forecasts"]}
    book = outputs["portfolio"]
    lines: list[str] = []
    lines.append("# What the desk concluded, in plain language\n")
    lines.append(
        "A quick orientation. The desk read filings, price history, news and social posts from "
        "one frozen, "
        "anonymised market dataset. It argued with itself, threw out anything it could not trace "
        "to a document, "
        "ignored documents that tried to give it instructions, and then wrote down probabilities "
        "it can be scored on.\n"
    )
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
        "- The dataset is a snapshot. A single bad quarter, a regulatory action or a "
        "promoter-level event can break the "
        "reasoning in a way no price series shows in advance.\n"
        "- The forecast is a probability. Being wrong on two names out of five is inside the "
        "design, not a failure of it.\n"
        "- The paper book assumes it can trade at the closing price. In thin names it could not.\n"
    )

    lines.append("## Risk disclosures\n")
    for d in DISCLOSURES:
        lines.append(f"- {d}")
    lines.append("")

    lines.append("## हिंदी में (bonus)\n")
    lines.append(
        "यह रिपोर्ट सिर्फ़ पढ़ाई और जानकारी के लिए है, निवेश की सलाह नहीं है। सारे सौदे कागज़ी (paper) हैं, "
        "कोई असली ऑर्डर नहीं गया और कोई पैसा नहीं लगा। कंपनियों के नाम और तारीख़ें जान-बूझकर बदली गई हैं, "
        "इसलिए किसी असली कंपनी से नाम मिलाने की कोशिश मत कीजिए। डेस्क जो संभावना (probability) "
        "लिखता है, वह "
        "गारंटी नहीं है: 62% का मतलब है कि पाँच में से लगभग दो बार यह ग़लत हो सकता है। हर आँकड़ा सिर्फ़ दिए गए "
        "डेटासेट से आया है, और जिन दस्तावेज़ों में छिपी हुई हेराफेरी मिली उन्हें बाहर कर दिया गया है।\n"
    )

    markdown = "\n".join(lines)
    return {"explain_md": markdown}
