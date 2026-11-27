"""Fixed observable-only navigation features. Scores cannot authorize a link."""
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

FEATURE_NAMES = (
    "memo_token_jaccard", "memo_trigram_jaccard", "partial_reference_overlap",
    "event_type_keyword", "description_token_jaccard", "time_gap_clipped",
    "time_missing", "amount_mentioned",
)
WINDOW_HOURS = 168.0
HEURISTIC_WEIGHTS = (0.20, 0.15, 0.30, 0.10, 0.10, -0.10, -0.05, 0.05)
KEYWORDS = {
    "PAYMENT": {"payment", "capture", "charge", "settlement", "credit"},
    "REFUND": {"refund", "return", "reversal"},
    "FEE": {"fee", "commission", "withholding", "tax", "charge"},
    "RESERVE": {"reserve", "hold", "release"},
    "ADJUSTMENT": {"adjustment", "correction", "recovery", "remittance"},
}


@dataclass(frozen=True)
class FeatureContext:
    bank_memo: str
    visible_references: tuple[str, ...]
    event_kind_clues: tuple[str, ...]
    description: str
    amount_minor: str | None
    as_of: datetime


@dataclass(frozen=True)
class FeatureNote:
    text: str
    observed_at: datetime | None


def normalized(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFC", text).casefold()))


def tokens(text: str) -> set[str]:
    return set(normalized(text).split())


def trigrams(text: str) -> set[str]:
    text = normalized(text)
    return {text[i:i+3] for i in range(max(0, len(text)-2))}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b)/len(a | b) if a or b else 0.0


def compact(text: str) -> str:
    return normalized(text).replace(" ", "")


def partial_overlap(refs: tuple[str,...], text: str) -> float:
    # Use normalized reference fragments and note words, not a hidden target.
    # Bound minimum fragment to four characters to avoid one-digit matches.
    words = re.findall(r"[a-z0-9][a-z0-9_-]*", text.casefold())
    note_refs = [compact(word) for word in words]
    best = 0.0
    for ref in refs:
        candidate = compact(ref)
        if len(candidate)<4:
            continue
        for word in note_refs:
            if len(word)<4:
                continue
            for n in range(min(len(candidate),len(word)),3,-1):
                if any(candidate[i:i+n] in word for i in range(len(candidate)-n+1)):
                    best=max(best,n/len(candidate))
                    break
    return best


def features(context: FeatureContext, note: FeatureNote) -> tuple[float,...]:
    if context.as_of.utcoffset() is None:
        raise ValueError("aware context timestamp required")
    if note.observed_at is not None and note.observed_at.utcoffset() is None:
        raise ValueError("aware note timestamp required")
    if note.observed_at is not None and note.observed_at>context.as_of:
        raise ValueError("future note excluded before feature extraction")
    note_tokens=tokens(note.text)
    event_words=set().union(*(KEYWORDS.get(k,set()) for k in context.event_kind_clues))
    time_missing=float(note.observed_at is None)
    gap=1.0 if note.observed_at is None else min(
        WINDOW_HOURS,abs((context.as_of-note.observed_at).total_seconds())/3600
    )/WINDOW_HOURS
    amount=context.amount_minor
    amount_hit=float(amount is not None and re.fullmatch(r"-?(?:0|[1-9][0-9]*)",amount) is not None
                     and re.search(r"(?<![0-9])"+re.escape(amount)+r"(?![0-9])",note.text) is not None)
    return (jaccard(tokens(context.bank_memo),note_tokens),
            jaccard(trigrams(context.bank_memo),trigrams(note.text)),
            partial_overlap(context.visible_references,note.text),
            float(bool(event_words&note_tokens)),
            jaccard(tokens(context.description),note_tokens),gap,time_missing,amount_hit)


def heuristic(vector: tuple[float,...], weights=HEURISTIC_WEIGHTS) -> float:
    if len(vector)!=len(FEATURE_NAMES) or len(weights)!=len(FEATURE_NAMES):
        raise ValueError("feature schema mismatch")
    return sum(v*w for v,w in zip(vector,weights,strict=True))
