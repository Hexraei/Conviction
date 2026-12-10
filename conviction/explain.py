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

HINDI_MONTHS = (
    "जनवरी",
    "फ़रवरी",
    "मार्च",
    "अप्रैल",
    "मई",
    "जून",
    "जुलाई",
    "अगस्त",
    "सितंबर",
    "अक्टूबर",
    "नवंबर",
    "दिसंबर",
)
TAMIL_MONTHS = (
    "ஜனவரி",
    "பிப்ரவரி",
    "மார்ச்",
    "ஏப்ரல்",
    "மே",
    "ஜூன்",
    "ஜூலை",
    "ஆகஸ்ட்",
    "செப்டம்பர்",
    "அக்டோபர்",
    "நவம்பர்",
    "டிசம்பர்",
)


def _date_in(value, months: tuple[str, ...]) -> str | None:
    """`2026-12-08` as `8 दिसंबर 2026` or `8 டிசம்பர் 2026`, in the given month names."""
    parts = str(value or "").split("-")
    if len(parts) != 3:
        return None
    try:
        year, month, day = (int(part) for part in parts)
    except ValueError:
        return None
    if not 1 <= month <= 12:
        return None
    return f"{day} {months[month - 1]} {year}"


def _with_probability(rows: list[dict]) -> list[dict]:
    """The rows that carry a probability, so a missing one is skipped rather than guessed."""
    return [r for r in rows if isinstance(r.get("probability"), (int, float))]


def _run_figures(outputs: dict) -> tuple[dict | None, dict | None]:
    """The strongest holding and the strongest name overall, as the run scored them."""
    book = outputs.get("portfolio") or {}
    holdings = _with_probability(list(book.get("holdings") or []))
    forecasts = _with_probability(list(outputs.get("forecasts") or []))
    top_holding = max(holdings, key=lambda r: r["probability"]) if holdings else None
    top_any = max(forecasts, key=lambda r: r["probability"]) if forecasts else None
    return top_holding, top_any


def _documents_line(outputs: dict, many: str, none: str) -> str | None:
    """The documents-read sentence in the caller's language, or None when the run has no count."""
    screening = outputs.get("screening") or {}
    documents = screening.get("usable_docs")
    if documents is None:
        documents = (outputs.get("dataset") or {}).get("documents")
    if not documents:
        return None
    quarantined = screening.get("quarantined_docs")
    excluded = len(quarantined) if isinstance(quarantined, list) else quarantined
    return (many if excluded else none).format(documents=documents, excluded=excluded or 0)


def hindi(outputs: dict) -> str:
    """The Hindi section, written from this run's own figures.

    Every number here is read off the run: the horizon and the cutoff date, how many
    names the desk scored and how many the book holds, the strongest holding and its
    probability, the documents read and how many were thrown out as manipulated. A
    figure the outputs do not carry drops its sentence instead of being invented, and
    the example in the probability warning is this run's own call rather than a fixed
    number that a reader could mistake for the run's result.
    """
    live = is_live(outputs)
    holdings = (outputs.get("portfolio") or {}).get("holdings") or []
    top_holding, top_any = _run_figures(outputs)
    sentences: list[str] = []

    sentences.append(
        "यह रिपोर्ट सिर्फ़ पढ़ाई और जानकारी के लिए है, निवेश की सलाह नहीं। सारे सौदे कागज़ी "
        "(paper) हैं: कोई असली ऑर्डर नहीं गया और कोई पैसा नहीं लगा।"
    )

    horizon = outputs.get("horizon_days")
    as_of = _date_in(outputs.get("as_of"), HINDI_MONTHS)
    if horizon and as_of:
        sentences.append(f"यह अनुमान {as_of} के डेटा के बाद के {horizon} कारोबारी दिनों के लिए है।")
    elif horizon:
        sentences.append(f"यह अनुमान अगले {horizon} कारोबारी दिनों के लिए है।")
    elif as_of:
        sentences.append(f"यह अनुमान {as_of} तक के डेटा पर बना है।")

    scored = len(outputs.get("forecasts") or [])
    if scored and holdings:
        sentences.append(
            f"डेस्क ने {scored} नामों को आँका और उनमें से {len(holdings)} को अपनी किताब में रखा।"
        )
    elif scored:
        sentences.append(f"डेस्क ने {scored} नामों को आँका।")

    if top_holding is not None:
        sentences.append(
            f"सबसे भरोसेमंद होल्डिंग {top_holding['company']} है: डेस्क मानता है कि बाज़ार से "
            f"बेहतर करने की इसकी संभावना (probability) {top_holding['probability'] * 100:.0f}% है।"
        )
    elif holdings:
        sentences.append(f"किताब में सबसे ऊपर {holdings[0]['company']} है।")

    documents = _documents_line(
        outputs,
        many="कुल {documents} दस्तावेज़ पढ़े गए। इनमें से {excluded} में छिपी हुई हेराफेरी मिली, "
        "इसलिए उन्हें बाहर कर दिया गया।",
        none="कुल {documents} दस्तावेज़ पढ़े गए। इनमें से किसी को हेराफेरी के कारण पूरी तरह बाहर "
        "नहीं करना पड़ा।",
    )
    if documents:
        sentences.append(documents)

    if live:
        sentences.append(
            "यहाँ असली NSE कंपनियों के असली कारोबारी भाव और उनके बारे में छपी ख़बरें इस्तेमाल हुई "
            "हैं, जो चलाने के समय सार्वजनिक स्रोतों से ली गईं।"
        )
    else:
        sentences.append(
            "यहाँ कंपनियों के नाम और तारीख़ें जान-बूझकर बदली गई हैं, इसलिए इन्हें किसी असली "
            "कंपनी से जोड़कर मत देखिए।"
        )

    example = top_holding or top_any
    if example is not None:
        probability = example["probability"]
        misses = max(1, round(5 * (1 - probability)))
        sentences.append(
            f"डेस्क जो संभावना (probability) लिखता है, वह गारंटी नहीं है: {probability * 100:.0f}% "
            f"का मतलब यह नहीं कि बात पक्की है, ऐसा अनुमान पाँच में से लगभग {misses} बार ग़लत हो "
            "सकता है।"
        )
    else:
        sentences.append(
            "डेस्क जो संभावना (probability) लिखता है, वह गारंटी नहीं है, और कोई अनुमान पक्का नहीं "
            "होता।"
        )

    return " ".join(sentences) + "\n"


def tamil(outputs: dict) -> str:
    """The Tamil section, on the same rules as the Hindi one: this run's own figures only.

    Written in the Tamil a first-time investor reads, not a translation of the English
    page. Anything the outputs do not carry is left out, and the probability in the
    warning is the run's own call.
    """
    live = is_live(outputs)
    holdings = (outputs.get("portfolio") or {}).get("holdings") or []
    top_holding, top_any = _run_figures(outputs)
    sentences: list[str] = []

    sentences.append(
        "இந்த அறிக்கை படிப்பதற்கும் தகவலுக்கும் மட்டுமே; இது முதலீட்டு ஆலோசனை அல்ல. எல்லா "
        "வணிகமும் காகிதத்தில் (paper) மட்டுமே: உண்மையான ஆர்டர் எதுவும் போகவில்லை, பணம் எதுவும் "
        "முதலீடாகவில்லை."
    )

    horizon = outputs.get("horizon_days")
    as_of = _date_in(outputs.get("as_of"), TAMIL_MONTHS)
    if horizon and as_of:
        sentences.append(
            f"இந்த மதிப்பீடு {as_of} தரவுக்குப் பிறகு வரும் {horizon} வர்த்தக நாட்களுக்கானது."
        )
    elif horizon:
        sentences.append(f"இந்த மதிப்பீடு அடுத்த {horizon} வர்த்தக நாட்களுக்கானது.")
    elif as_of:
        sentences.append(f"இந்த மதிப்பீடு {as_of} வரையிலான தரவை வைத்து எழுதப்பட்டது.")

    scored = len(outputs.get("forecasts") or [])
    if scored and holdings:
        sentences.append(
            f"டெஸ்க் {scored} நிறுவனங்களை மதிப்பீடு செய்தது; அவற்றில் {len(holdings)}ஐ மட்டும் "
            "தன் காகிதக் கணக்கில் வைத்திருக்கிறது."
        )
    elif scored:
        sentences.append(f"டெஸ்க் {scored} நிறுவனங்களை மதிப்பீடு செய்தது.")

    if top_holding is not None:
        sentences.append(
            f"அதிக நம்பிக்கையான பங்கு {top_holding['company']}: சந்தையை விட சிறப்பாகச் செய்யும் "
            f"வாய்ப்பு (probability) {top_holding['probability'] * 100:.0f}% என்று டெஸ்க் "
            "கணக்கிடுகிறது."
        )
    elif holdings:
        sentences.append(f"கணக்கில் முதல் இடத்தில் {holdings[0]['company']} உள்ளது.")

    documents = _documents_line(
        outputs,
        many="மொத்தம் {documents} ஆவணங்கள் படிக்கப்பட்டன. அவற்றில் {excluded} ஆவணங்கள் "
        "செயற்கையாகத் திருத்தப்பட்டவை எனக் கண்டறியப்பட்டு விலக்கப்பட்டன.",
        none="மொத்தம் {documents} ஆவணங்கள் படிக்கப்பட்டன. அவற்றில் எதையும் செயற்கையாகத் "
        "திருத்தப்பட்ட ஆவணம் என்பதற்காக முழுமையாக விலக்க வேண்டியிருக்கவில்லை.",
    )
    if documents:
        sentences.append(documents)

    if live:
        sentences.append(
            "இங்கே உண்மையான NSE நிறுவனங்களின் உண்மையான வர்த்தக விலைகளும், அவற்றைப் பற்றிய "
            "செய்திகளும் பயன்படுத்தப்பட்டுள்ளன; இவை இயக்கிய நேரத்தில் பொதுவான ஆதாரங்களில் "
            "இருந்து எடுக்கப்பட்டவை."
        )
    else:
        sentences.append(
            "இங்கே நிறுவனங்களின் பெயர்களும் தேதிகளும் வேண்டுமென்றே மாற்றப்பட்டுள்ளன; எனவே "
            "இவற்றை உண்மையான நிறுவனங்களுடன் ஒப்பிட வேண்டாம்."
        )

    example = top_holding or top_any
    if example is not None:
        probability = example["probability"]
        misses = max(1, round(5 * (1 - probability)))
        sentences.append(
            f"டெஸ்க் சொல்லும் probability உறுதிமொழி அல்ல: {probability * 100:.0f}% என்றால் அது "
            f"நிச்சயம் நடக்கும் என்று அர்த்தமல்ல; இது போன்ற மதிப்பீடு ஐந்தில் ஏறக்குறைய {misses} "
            "முறை தவறாகலாம்."
        )
    else:
        sentences.append(
            "டெஸ்க் சொல்லும் probability உறுதிமொழி அல்ல; எந்த மதிப்பீடும் நிச்சயமானது அல்ல."
        )

    return " ".join(sentences) + "\n"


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
    lines.append(hindi(outputs))
    lines.append("## தமிழில் (bonus)\n")
    lines.append(tamil(outputs))

    markdown = "\n".join(lines)
    return {"explain_md": markdown}
