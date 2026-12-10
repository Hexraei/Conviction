"""The judge's stance: the evidence balance first, the probability band second."""

from __future__ import annotations

from .config import STANCE_CAUTIOUS, STANCE_CONSTRUCTIVE

EVIDENCE_MARGIN = 0.5  # about half of one quote's weight: below it the evidence is a tie


def stance_from_balance(balance: float, probability: float) -> str:
    """The stance, decided by the evidence balance first and the probability band second.

    The balance is bull strength minus bear strength minus 0.3 of the risk flags. A clear
    lead for the bull reads constructive, a clear lead for the bear reads cautious, and a
    tie falls to the probability band. A lead never reads against which side of 50% the
    probability sits on: a bull lead on a name priced below 50%, or a bear lead above it,
    reads neutral, because the two would contradict each other on the page.
    """
    if balance >= EVIDENCE_MARGIN:
        return "constructive" if probability >= 0.5 else "neutral"
    if balance <= -EVIDENCE_MARGIN:
        return "cautious" if probability <= 0.5 else "neutral"
    return band_stance(probability)


def band_stance(probability: float) -> str:
    """The stance the probability band alone gives."""
    if probability >= STANCE_CONSTRUCTIVE:
        return "constructive"
    if probability <= STANCE_CAUTIOUS:
        return "cautious"
    return "neutral"
