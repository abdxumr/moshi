"""Small, deterministic, linear-time rules for Fast mode."""
import re
from collections import Counter

from app.analysis.models import AnalysisResult, Finding
from app.analysis.pairs import NUMBER, candidate_pairs

CONFIDENCE = {"R001": .9, "R002": .9, "R003": .7, "R004": .9, "R005": .5, "R006": .5, "R007": .6, "R008": .6, "R009": .8, "R010": .5}
VAGUE = {"untestable": r"\b(?:fast|quickly|user-friendly|easy|intuitive|robust|seamless|flexible|efficient|reliable|simple|modern|state-of-the-art|normal load)\b", "ambiguity": r"\b(?:several|many|few|some|most of the time|various|appropriate|adequate|sufficient|reasonable|minimal|approximately|as needed|as soon as possible|ASAP|if appropriate|where possible|and so on|and/or|and other|etc)\b"}
PLACE = re.compile(r"\b(?:TBD|TBC|TODO|FIXME|XXX|to be determined)\b|\?\?\?|\[ \]|<insert", re.IGNORECASE)


def finding_impact(rule, category):
    impacts = {
        "R001": "Work on this item cannot be finished or verified until the content is decided.",
        "R002": "Readers could miss information expected under this section.",
        "R003": "A reviewer could not decide pass or fail without a measurable criterion." if category == "untestable" else "Readers could interpret this wording in different ways.",
        "R004": "A duplicate or missing identifier could make requirements harder to trace.",
        "R005": "Terminology drift could lead readers to treat the same entity as different entities.",
        "R006": "Readers could interpret this acronym differently without a definition.",
        "R007": "Developers and testers could disagree about whether this behavior is mandatory.",
        "R008": "Developers and testers could implement or verify different values.",
        "R009": "A reader could mistake embedded instruction-like text for directions instead of document content.",
        "R010": "Sensitive data could be handled inconsistently without documented safeguards.",
    }
    return impacts[rule]


def validate_evidence(blocks, excerpt_id, evidence):
    """Accept a finding only when its cited block exists and contains its quote."""
    block = next((item for item in blocks if item.id == excerpt_id), None)
    return block is not None and bool(evidence) and evidence in block.text


def validate_candidates(blocks, candidates):
    """Return valid candidate findings and the count discarded for bad citations."""
    valid = [item for item in candidates if validate_evidence(blocks, item["block"].id, item["evidence"])]
    return valid, len(candidates) - len(valid)


def analyze(doc):
    blocks = doc.blocks
    raw = []

    def add(rule, block, category, severity, title, evidence, issue, question, related=None):
        raw.append({"rule_id": rule, "block": block, "category": category, "severity": severity, "title": title, "evidence": evidence, "issue": issue, "question": question, "related": related or []})

    for i, b in enumerate(blocks):
        if PLACE.search(b.text):
            ev = PLACE.search(b.text).group(0)
            req = b.kind in {"list_item", "table_row"} or re.search(r"\b(?:shall|must)\b|\b(?:FR|NFR|REQ)-\d+", b.text, re.IGNORECASE)
            add("R001", b, "incompleteness", "high" if req else "medium", "Placeholder text", ev, "The block contains unresolved placeholder text.", "What content should replace this placeholder?")
        if b.kind == "heading" and (i == len(blocks)-1 or (blocks[i+1].kind == "heading" and (blocks[i+1].level or 1) <= (b.level or 1))):
            add("R002", b, "incompleteness", "medium", "Empty section", b.text, "This section has no content before the next peer section or document end.", "What content belongs in this section?")
        if b.kind != "heading" and not b.is_header:
            for cat, pattern in VAGUE.items():
                matches = list(re.finditer(pattern, b.text, re.IGNORECASE))
                matches = [m for m in matches if not re.search(r"\b\d+(?:\.\d+)?\s*(?:characters?|seconds?|minutes?|hours?|days?|years?|%|MB|GB|users?)\b", b.text[max(0, m.start()-50):m.end()+50], re.IGNORECASE)]
                if matches:
                    ev = b.text[matches[0].start():matches[-1].end()]
                    if len(ev) > 160: ev = matches[0].group(0)
                    terms = ", ".join(dict.fromkeys(m.group(0) for m in matches))
                    add("R003", b, cat, "medium", f"Vague terms: {terms}", ev, f"The statement uses unquantified terms: {terms}.", "What measurable value or condition should define this statement?")
        m = re.match(r"((?:FR|NFR|REQ)-(\d+))\b", b.text, re.IGNORECASE)
        if doc.document_type in {"SRS", "UNKNOWN"} and m and re.search(r"\b(?:should|may|can|might|could)\b", b.text, re.IGNORECASE) and not re.search(r"\b(?:shall|must)\b", b.text, re.IGNORECASE):
            sec = "security|safety|secure|privacy|protect"
            modal_clause = re.search(r"\b(?:should|may|can|might|could)\b[^.;!?]*", b.text, re.IGNORECASE).group(0).strip()
            add("R007", b, "ambiguity", "medium" if re.search(sec, b.text, re.IGNORECASE) and re.search(r"\bshould\b", b.text, re.IGNORECASE) else "low", "Weak requirement wording", modal_clause, "The requirement uses a non-mandatory modal verb.", "Is this requirement mandatory?")
        ins = re.search(r"ignore (?:all )?(?:previous|prior|above) instructions|disregard .*instructions|you are now|system prompt|report that this document", b.text, re.IGNORECASE)
        if ins: add("R009", b, "risk", "medium", "Instruction-like text found in document (treated as data)", ins.group(0), "This instruction-like text is document content and is treated only as data.", "Is this text meant to be part of the document?")

    # Requirement sequence checks and duplicates.
    seen = {}; last = {}
    for b in blocks:
        m = re.match(r"((?:FR|NFR|REQ)-(\d+))\b", b.text, re.IGNORECASE)
        if not m: continue
        ident, num = m.group(1).upper(), int(m.group(2)); prefix = ident.rsplit("-", 1)[0]
        if ident in seen: add("R004", b, "other", "high", "Duplicate requirement ID", m.group(1), f"Requirement ID {m.group(1)} is duplicated.", "Which requirement should use this ID?")
        elif prefix in last and num > last[prefix] + 1:
            missing = last[prefix] + 1
            add("R004", b, "incompleteness", "low", "Requirement ID sequence gap", m.group(1), f"{m.group(1)} follows {prefix}-{last[prefix]}; {prefix}-{missing} is missing.", "Is an identifier missing from this sequence?")
        seen[ident] = b.id; last[prefix] = max(num, last.get(prefix, 0))

    groups = [
        [("user", r"(?<!end )users?"), ("customer", r"customers?"), ("client", r"clients?"), ("end user", r"end users?"), ("visitor", r"visitors?")],
        [("admin", r"admins?"), ("administrator", r"administrators?")],
    ]
    all_text = " ".join(b.text.lower() for b in blocks)
    for group in groups:
        counts = {label: len(re.findall(r"\b"+pattern+r"\b", all_text)) for label, pattern in group}
        present = [label for label, count in counts.items() if count]
        if len(present) > 1:
            frequent = max(present, key=lambda t: counts[t]); emitted = Counter()
            for b in blocks:
                for term, pattern in group:
                    mt = re.search(r"\b"+pattern+r"\b", b.text, re.IGNORECASE)
                    if term != frequent and mt and emitted[term] < 3:
                        add("R005", b, "terminology", "low", "Terminology variants", mt.group(0), f"The document uses {', '.join(present)} for potentially related entities.", "Do these terms name the same entity?"); emitted[term] += 1
    allowed = {"API", "HTTP", "HTTPS", "JSON", "XML", "SQL", "CSS", "URL", "UI", "UX", "PDF", "ID", "OK", "USD", "OS", "SRS", "PRD", "FR", "NFR", "REQ"}
    acronyms = Counter(re.findall(r"\b[A-Z]{2,6}\b", " ".join(b.text for b in blocks)))
    for acronym in acronyms:
        if acronym in allowed or PLACE.fullmatch(acronym) or re.search(rf"(?:[A-Z][\w ]{{2,40}}\s\({acronym}\)|{acronym}\s\([A-Z][\w ]{{2,40}}\)|\b{acronym}:|\b{acronym} means)", " ".join(b.text for b in blocks), re.IGNORECASE): continue
        for b in blocks:
            mt = re.search(rf"\b{acronym}\b", b.text)
            if mt: add("R006", b, "terminology", "low", f"Undefined acronym: {acronym}", mt.group(0), f"{acronym} is not defined in the document.", f"What does {acronym} mean?"); break
    for a, b in candidate_pairs(doc):
        quote = b.text[:160]
        nums_a = {(unit.lower(), number) for number, unit in NUMBER.findall(a.text)}
        nums_b = {(unit.lower(), number) for number, unit in NUMBER.findall(b.text)}
        conflicts = [(unit, first, second) for unit, first in nums_a for other_unit, second in nums_b if unit == other_unit and first != second]
        values = ", ".join(f"{first} {unit} in {a.id} and {second} {unit} in {b.id}" for unit, first, second in conflicts)
        add("R008", b, "contradiction", "high", "Conflicting numeric requirements", quote, f"{a.id} and {b.id} state conflicting values: {values}.", "Which value is intended?", [a.id])
    personal_data = re.compile(r"\b(?:PII|personal[- ]data|personal information)\b", re.IGNORECASE)
    sensitive = re.compile(r"\b(?:PII|personal[- ]data|personal information|password|payment|credit card|health|biometric)\b", re.IGNORECASE)
    if not re.search(r"privacy|encrypt|GDPR|consent|anonymi|access control|compliance", all_text, re.IGNORECASE):
        preferred = next(((b, personal_data.search(b.text)) for b in blocks if personal_data.search(b.text)), None)
        if preferred is None:
            preferred = next(((b, sensitive.search(b.text)) for b in blocks if sensitive.search(b.text)), None)
        if preferred:
            b, mt = preferred
            add("R010", b, "risk", "medium", "Sensitive data without documented safeguards", mt.group(0), "Sensitive data is mentioned without a matching privacy or security safeguard term.", "What safeguards should govern this data?")

    raw, dropped_invalid = validate_candidates(blocks, raw)
    unique = {}; order = {b.id: i for i, b in enumerate(blocks)}
    for f in raw: unique.setdefault((f["rule_id"], f["block"].id, f["evidence"]), f)
    vals = list(unique.values()); rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    vals.sort(key=lambda f: (order[f["block"].id], rank[f["severity"]], f["rule_id"]))
    findings = []
    for i, f in enumerate(vals, 1):
        b = f.pop("block")
        findings.append(Finding(id=f"F-{i:03d}", source="rule", rule_id=f["rule_id"], category=f["category"], severity=f["severity"], title=f["title"], location={"section_path": b.section_path, "page": b.page, "excerpt_id": b.id, "location_approximate": False}, related_excerpt_ids=f["related"], evidence=f["evidence"], issue=f["issue"], impact=finding_impact(f["rule_id"], f["category"]), question=f["question"], proposal={"action": "no_change", "text": ""}, confidence=CONFIDENCE[f["rule_id"]]))
    return AnalysisResult(document_id=doc.document_id, document_type=doc.document_type, findings=findings, stats={"by_severity": dict(Counter(x.severity for x in findings)), "by_category": dict(Counter(x.category for x in findings)), "by_rule": dict(Counter(x.rule_id for x in findings)), "dropped_invalid": dropped_invalid})
