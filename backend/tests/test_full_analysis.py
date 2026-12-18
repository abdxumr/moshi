from app.analysis.validate import clean_json, parse_findings
from app.analysis.windows import build_windows
from app.parsers.models import NormalizedDocument


def test_windows_prefer_headings_overlap_and_skip_short_content():
    doc=NormalizedDocument()
    doc.add_block("heading","One", "One",level=1)
    doc.add_block("paragraph","A paragraph with enough words to analyze safely.","One")
    doc.add_block("heading","Two", "Two",level=1)
    doc.add_block("paragraph","A second paragraph with enough words to analyze safely.","Two")
    windows,skipped=build_windows(doc,limit=55)
    assert len(windows)==2 and skipped==2
    assert windows[1]["blocks"][0]["context"] is True
    only_headings,skipped=build_windows(NormalizedDocument(blocks=[doc.blocks[0],doc.blocks[2]]))
    assert not only_headings and skipped==2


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
