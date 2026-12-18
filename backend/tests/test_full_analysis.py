from app.analysis.validate import clean_json, parse_findings
from app.analysis.windows import build_windows
from app.parsers.models import NormalizedDocument


def test_windows_prefer_headings_overlap_and_skip_short_content():
    doc=NormalizedDocument()
    doc.add_block("heading","One", "One",level=1)
    doc.add_block("paragraph","A paragraph with enough words to analyze safely.","One")
    doc.add_block("heading","Two", "Two",level=1)
    doc.add_block("paragraph","A second paragraph with enough words to analyze safely.","Two")
    windows,skipped=build_windows(doc,limit=2800)
    assert len(windows)==1 and skipped==0
    assert all(item["block"].kind != "heading" or index + 1 < len(windows[0]["blocks"]) for index, item in enumerate(windows[0]["blocks"]))
    only_headings,skipped=build_windows(NormalizedDocument(blocks=[doc.blocks[0],doc.blocks[2]]))
    assert not only_headings and skipped==1


def test_short_multi_section_document_packs_into_one_or_two_windows():
    doc = NormalizedDocument()
    for index in range(3):
        section = f"Section {index}"
        doc.add_block("heading", section, section, level=1)
        doc.add_block("paragraph", f"Requirement details {index}. " + "A measurable system requirement describes expected behavior. " * 9, section)
    windows, skipped = build_windows(doc)
    assert 1 <= len(windows) <= 2
    assert skipped == 0


def test_long_document_breaks_at_heading_after_window_is_over_sixty_percent_full():
    doc = NormalizedDocument()
    for index in range(5):
        section = f"Section {index}"
        doc.add_block("heading", section, section, level=1)
        doc.add_block("paragraph", f"Requirement details {index}. " + "A measurable system requirement describes expected behavior. " * 9, section)
    windows, _ = build_windows(doc, limit=1800)
    assert len(windows) >= 2
    assert windows[0]["blocks"][-1]["block"].kind != "heading"
    assert windows[1]["blocks"][1]["block"].kind == "heading"
    assert windows[1]["blocks"][0]["context"] is True


def test_window_never_ends_with_a_heading():
    doc = NormalizedDocument()
    for index in range(4):
        section = f"Section {index}"
        doc.add_block("heading", section, section, level=1)
        doc.add_block("paragraph", "The service shall provide measurable behavior for this section.", section)
    windows, _ = build_windows(doc, limit=120)
    assert all(window["blocks"][-1]["block"].kind != "heading" for window in windows)


def test_window_character_limits_include_overlap_and_rendering():
    doc = NormalizedDocument()
    for index in range(6):
        section = f"Section {index}"
        doc.add_block("heading", section, section, level=1)
        doc.add_block("paragraph", f"REQ-{index} " + "The system shall retain required information. " * 5, section)
    limit = 600
    windows, _ = build_windows(doc, limit=limit)
    assert len(windows) > 1
    assert all(len(window["text"]) <= limit for window in windows)


def test_sections_filter_and_think_strip():
    doc=NormalizedDocument();doc.add_block("paragraph","This is long enough to be analyzed in this section.","A");doc.add_block("paragraph","This is long enough to be analyzed in the other section.","B")
    windows,_=build_windows(doc,sections=["B"])
    assert len(windows)==1 and windows[0]["section_path"]=="B"
    assert clean_json('<think>private reasoning</think>```json\n{"findings": []}\n```')=='{"findings": []}'


def test_bad_evidence_is_dropped_and_fuzzy_evidence_repaired():
    doc=NormalizedDocument();doc.add_block("paragraph","The system shall expire sessions after idle periods.","Security")
    block=doc.blocks[0]
    base={"category":"incompleteness","severity":"medium","title":"Idle time unclear","excerpt_id":block.id,"evidence":"expired sessions after idle periods","issue":"Unclear.","impact":"Could vary.","question":"How long?","proposal":{"action":"no_change","text":""},"assumptions":[]}
    findings,dropped=parse_findings({"findings":[base]},{block.id:block})
    assert dropped==0 and findings[0].evidence=="expire sessions after idle periods."
    base["evidence"]="totally unrelated words here"
    findings,dropped=parse_findings({"findings":[base]},{block.id:block})
    assert not findings and dropped==1
