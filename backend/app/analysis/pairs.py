"""Deterministic candidate requirement pairs for numeric conflicts."""
import re

UNITS = r"characters?|seconds?|minutes?|hours?|days?|years?|%|MB|GB|users?"
NUMBER = re.compile(rf"(\d+(?:\.\d+)?)\s*({UNITS})\b", re.IGNORECASE)
STOP = {"the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "shall", "must", "should", "may", "can", "will", "be", "is", "are", "within", "at", "least", "maximum", "minimum", "system", "require", "login", "log", "contain", "including"}


def candidate_pairs(doc):
    blocks = [b for b in doc.blocks if b.kind in {"list_item", "table_row"} or re.match(r"(?:FR|NFR|REQ)-\d+\b", b.text, re.IGNORECASE) or re.search(r"\b(?:shall|must)\b", b.text, re.IGNORECASE)]
    values = [(b, [(n, u.lower()) for n, u in NUMBER.findall(b.text)]) for b in blocks]
    result = []
    for i, (a, nums_a) in enumerate(values):
        words_a = {word[:-1] if word.endswith("s") and len(word) > 3 else word for word in re.findall(r"[a-z]+", a.text.lower())} - STOP
        for b, nums_b in values[i + 1:]:
            words_b = {word[:-1] if word.endswith("s") and len(word) > 3 else word for word in re.findall(r"[a-z]+", b.text.lower())} - STOP
            union = words_a | words_b
            overlap = len(words_a & words_b) / len(union) if union else 0
            if overlap >= .3 and any(ua == ub and na != nb for na, ua in nums_a for nb, ub in nums_b):
                result.append((a, b))
    return result
