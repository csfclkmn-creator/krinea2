"""Pure-Python rapidfuzz compatibility shim for Android (Chaquopy)."""
from difflib import SequenceMatcher


class _Fuzz:
    @staticmethod
    def ratio(a: str, b: str) -> float:
        return SequenceMatcher(None, a or "", b or "").ratio() * 100.0

    @staticmethod
    def partial_ratio(a: str, b: str) -> float:
        a = a or ""
        b = b or ""
        if not a or not b:
            return 0.0
        shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
        m = SequenceMatcher(None, shorter, longer)
        blocks = m.get_matching_blocks()
        best = 0.0
        for block in blocks:
            long_start = max(block.b - block.a, 0)
            long_end = long_start + len(shorter)
            window = longer[long_start:long_end]
            score = SequenceMatcher(None, shorter, window).ratio() * 100.0
            if score > best:
                best = score
        return best


class _Process:
    @staticmethod
    def extract(query: str, choices, scorer=None, score_cutoff: float = 0.0, limit=None):
        scorer = scorer or _Fuzz.ratio
        results = []
        for idx, choice in enumerate(choices):
            score = float(scorer(query, choice))
            if score >= score_cutoff:
                results.append((choice, score, idx))
        results.sort(key=lambda x: -x[1])
        return results if limit is None else results[:limit]


fuzz = _Fuzz()
process = _Process()
