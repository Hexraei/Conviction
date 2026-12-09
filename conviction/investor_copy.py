"""Plain 'what this means for you' copy per stock with static fallbacks."""
from __future__ import annotations

import json
from typing import Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .providers import Provider, TokenLedger

DISCLAIMER = (
    "Educational research only, not investment advice. Paper portfolio only; no real orders or money at risk."
)


def _static_en(company: str, prob: float, horizon: int, sector: str) -> str:
    if prob >= 0.58:
        lean = "leans positive"
    elif prob <= 0.42:
        lean = "leans cautious"
    else:
        lean = "is close to a coin flip"
    return (
        f"For {company} ({sector}), the desk estimates about a {prob*100:.0f}% chance of beating the "
        f"overall index over the next {horizon} trading days. That {lean} based on screened filings, "
        f"news tone and price behaviour in the dataset."
    )


_HINDI: Dict[str, str] = {}
_TAMIL: Dict[str, str] = {}


def _static_hi(company: str, prob: float, horizon: int) -> str:
    key = f"{prob:.2f}-{horizon}"
    if key not in _HINDI:
        _HINDI[key] = (
            f"{company}: अगले {horizon} कारोबारी दिनों में इंडेक्स से बेहतर प्रदर्शन की संभावना लगभग "
            f"{prob*100:.0f}% है। यह शिक्षा के लिए अनुमान है, निवेश सलाह नहीं।"
        )
    return _HINDI[key].replace(company, company)


def _static_ta(company: str, prob: float, horizon: int) -> str:
    key = f"{prob:.2f}-{horizon}"
    if key not in _TAMIL:
        _TAMIL[key] = (
            f"{company}: அடுத்த {horizon} வர்த்தக நாட்களில் குறியீட்டை விட சிறப்பாக இருக்க "
            f"{prob*100:.0f}% வாய்ப்பு. இது கல்வி நோக்க உதவி மட்டுமே, முதலீட்டு ஆலோசனை அல்ல."
        )
    return _TAMIL[key].replace(company, company)


def build_gemini_map(outputs: Dict, provider: "Provider",
                     ledger: Optional["TokenLedger"] = None) -> Dict[str, Dict[str, str]]:
    if provider.name != "gemini":
        return {}
    horizon = outputs.get("horizon_days", 20)
    out: Dict[str, Dict[str, str]] = {}
    for f in outputs.get("forecasts", []):
        payload = {
            "company": f["company"],
            "sector": f.get("sector", ""),
            "probability": f["probability"],
            "horizon_days": horizon,
        }
        comp = provider.phrase("investor_locales", payload)
        if not comp:
            continue
        if ledger is not None:
            ledger.spend(comp.tokens_in + comp.tokens_out)
        try:
            data = json.loads(comp.text)
        except json.JSONDecodeError:
            continue
        if all(isinstance(data.get(k), str) for k in ("en", "hi", "ta")):
            out[f["company"]] = {"en": data["en"], "hi": data["hi"], "ta": data["ta"]}
    return out


def build_investor_notes(outputs: Dict, gemini_map: Optional[Dict[str, Dict[str, str]]] = None) -> List[Dict]:
    horizon = outputs.get("horizon_days", 20)
    notes: List[Dict] = []
    for f in outputs.get("forecasts", []):
        code = f["company"]
        prob = f["probability"]
        sector = f.get("sector", "")
        gm = (gemini_map or {}).get(code, {})
        notes.append({
            "company": code,
            "en": gm.get("en") or _static_en(code, prob, horizon, sector),
            "hi": gm.get("hi") or _static_hi(code, prob, horizon),
            "ta": gm.get("ta") or _static_ta(code, prob, horizon),
            "disclaimer": DISCLAIMER,
        })
    return notes