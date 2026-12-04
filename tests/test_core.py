import io
from types import SimpleNamespace

import pytest
from qdrant_client import QdrantClient

from conftest import HashEmbedder, load
from ijc_quality.annotate import annotate
from ijc_quality.llm_review import ClaudeReviewer, LLMReview, build_user_prompt
from ijc_quality.models import Category, Issue, ReviewReport, Severity
from ijc_quality.pipeline import run_review, spelling_score
from ijc_quality.rag import KnowledgeBase
from ijc_quality.report_export import to_markdown
from ijc_quality.settings import Settings, quality_grid
from ijc_quality.spelling import LanguageToolChecker, _build_chunks
from ijc_quality.visual import check_visual

PPTX = "a_relire/exemple_etude_marche_velos_cargo.pptx"
DOCX = "a_relire/exemple_note_restaurant_universitaire.docx"
PDF = "a_relire/exemple_audit_bde.pdf"


# ---------------------------------------------------------------- parsing
@pytest.mark.parametrize("rel,ftype,n", [(PPTX, "pptx", 6), (DOCX, "docx", 4), (PDF, "pdf", 3)])
def test_parse(rel, ftype, n):
    doc, _ = load(rel)
    assert doc.file_type == ftype
    assert len(doc.sections) == n
    assert doc.language == "fr"
    assert all(s.id and s.location for s in doc.sections)


def test_pptx_details():
    doc, _ = load(PPTX)
    assert doc.sections[3].has_chart
    assert "210 M€" in doc.sections[4].text
    assert doc.sections[1].has_page_number  # text-box slide numbers are detected
    assert "2" not in doc.sections[1].text.split()  # ...and removed from the text


def test_unsupported_format():
    from ijc_quality.parsers import parse_document
    with pytest.raises(ValueError):
        parse_document("x.txt", b"hello")


# ---------------------------------------------------------------- charter
def test_visual_flags_mistakes():
    doc, _ = load(PPTX)
    issues, score = check_visual(doc)
    problems = " ".join(i.problem for i in issues)
    assert "Comic Sans" in problems
    assert "FF0000" in problems
    assert "logo" in problems
    assert "sans source" in problems
    assert score < 3


def test_visual_reference_is_clean():
    doc, _ = load("references/reference_etude_marche_cosmetiques.pptx")
    issues, score = check_visual(doc)
    assert issues == [] and score == 5


# ---------------------------------------------------------------- spelling
class FakeLTSession:
    def __init__(self):
        self.calls = 0

    def post(self, url, data, timeout):
        self.calls += 1
        text = data["text"]
        matches = []
        for word, rule, repl in [("lyonais", "MORFOLOGIK_RULE_FR", "lyonnais"),
                                 ("IJC", "MORFOLOGIK_RULE_FR", "IJS"),
                                 ("  ", "WHITESPACE_RULE", " ")]:
            pos = text.find(word)
            if pos >= 0:
                matches.append({"offset": pos, "length": len(word), "message": "Faute",
                                "replacements": [{"value": repl}],
                                "context": {"text": text[max(0, pos - 10):pos + 20]},
                                "rule": {"id": rule, "issueType": "misspelling",
                                         "category": {"id": "TYPOS"}}})
        return SimpleNamespace(status_code=200, json=lambda: {"matches": matches},
                               raise_for_status=lambda: None)


def test_spelling_maps_locations_and_filters():
    doc, _ = load(PPTX)
    issues = LanguageToolChecker(Settings(), session=FakeLTSession()).check(doc)
    assert len(issues) == 1
    assert issues[0].quote == "lyonais"
    assert issues[0].location == "Slide 3"
    assert "lyonnais" in issues[0].suggestion


def test_chunking_respects_limit():
    doc, _ = load(DOCX)
    doc.sections[0].text = ("mot " * 3000 + "\n") * 3
    for c in _build_chunks(doc):
        assert len(c.text) <= 15_000 + 2


def test_spelling_score():
    doc, _ = load(DOCX)
    assert spelling_score(doc, []) == 5
    assert spelling_score(doc, [None] * 50) == 0


# ---------------------------------------------------------------- RAG
@pytest.fixture
def kb(tmp_path):
    s = Settings(qdrant_collection="test")
    return KnowledgeBase(s, embedder=HashEmbedder(), client=QdrantClient(":memory:"))


def test_rag_add_search_delete(kb):
    for rel in ("references/reference_etude_marche_cosmetiques.pptx",
                "references/reference_strategie_digitale.docx"):
        doc, data = load(rel)
        assert kb.add_document(doc, data, doc_type="Exemple") > 0
    docs = kb.list_documents()
    assert len(docs) == 2
    # re-import replaces instead of duplicating
    doc, data = load("references/reference_strategie_digitale.docx")
    kb.add_document(doc, data)
    assert len(kb.list_documents()) == 2

    target, _ = load(PPTX)
    refs = kb.find_references(target)
    assert refs and any(r.title == "Plan" for r in refs)
    kb.delete_document(docs[0]["doc_id"])
    assert len(kb.list_documents()) == 1


# ---------------------------------------------------------------- Claude
def _fake_review():
    return LLMReview(
        document_type="Étude de marché",
        summary="Livrable prometteur mais incohérent sur la taille du marché.",
        strengths=["Sujet bien cadré"],
        reference_comparison="Moins sourcé que les références.",
        issues=[
            {"category": "coherence", "severity": "critique", "section_id": "S5",
             "quote": "Le marché lyonnais atteint 210 M€ en 2024",
             "problem": "Contredit la slide 2 (120 M€).", "suggestion": "Harmoniser."},
            {"category": "chiffres", "severity": "majeur", "section_id": "[S4]",
             "quote": "", "problem": "Ventes non sourcées.", "suggestion": "Ajouter la source."},
            {"category": "structure", "severity": "mineur", "section_id": "ZZ",
             "quote": "", "problem": "Pas de prochaines étapes.", "suggestion": "Ajouter."},
        ],
        criteria=[{"criterion_id": c["id"], "score": 2, "justification": "ok"}
                  for c in quality_grid()["criteria"] if not c.get("automatic")],
    )


class FakeStream:
    def __init__(self, review):
        self.review = review

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return SimpleNamespace(stop_reason="end_turn", parsed_output=self.review, content=[])


class FakeClient:
    def __init__(self, review):
        self.kwargs = None
        outer = self

        class Messages:
            def stream(self, **kwargs):
                outer.kwargs = kwargs
                return FakeStream(review)

        self.beta = SimpleNamespace(messages=Messages())


def test_claude_reviewer_maps_output():
    doc, _ = load(PPTX)
    client = FakeClient(_fake_review())
    issues, criteria, raw = ClaudeReviewer(Settings(anthropic_api_key="x"), client).review(doc, [])
    assert client.kwargs["model"] == "claude-opus-5-5"
    assert client.kwargs["thinking"] == {"type": "adaptive"}
    assert issues[0].location == "Slide 5" and issues[0].severity == Severity.CRITIQUE
    assert issues[1].section_id == "S4"  # brackets stripped
    assert issues[2].location == "Document"  # unknown id
    assert {c.criterion_id for c in criteria} == {"structure", "coherence", "raisonnement",
                                                   "sources", "recommandations"}


def test_prompt_contains_markers_and_grid():
    doc, _ = load(PPTX)
    prompt = build_user_prompt(doc, [], quality_grid())
    assert "[S5 | Slide 5]" in prompt
    assert 'id "raisonnement"' in prompt
    assert 'id "forme"' not in prompt  # automatic criteria are not sent


def test_prompt_rejects_too_long_document():
    doc, _ = load(PPTX)
    with pytest.raises(ValueError):
        build_user_prompt(doc, [], quality_grid(), max_chars=50)


# ---------------------------------------------------------------- pipeline
def test_pipeline_full(kb):
    ref, data = load("references/reference_etude_marche_cosmetiques.pptx")
    kb.add_document(ref, data)
    doc, _ = load(PPTX)
    reviewer = ClaudeReviewer(Settings(anthropic_api_key="x"), FakeClient(_fake_review()))
    report = run_review(doc, Settings(), spell_checker=LanguageToolChecker(
        Settings(), session=FakeLTSession()), knowledge_base=kb, reviewer=reviewer)
    assert report.references_used == ["reference_etude_marche_cosmetiques.pptx"]
    assert 0 < report.global_score < 100
    assert not report.ready_for_review  # one critical issue
    assert {c.criterion_id for c in report.criteria} >= {"forme", "charte", "structure"}
    md = to_markdown(report)
    assert "210 M€" in md and "Grille Qualité" in md


def test_pipeline_without_claude():
    doc, _ = load(DOCX)
    report = run_review(doc, Settings())
    assert not report.ready_for_review
    assert any("Clé API" in w for w in report.warnings)
    assert all(i.category == Category.CHARTE for i in report.issues)


# ---------------------------------------------------------------- annotation
def _report(section_id, quote):
    return ReviewReport(filename="x", language="fr", summary="Résumé", issues=[
        Issue(category=Category.COHERENCE, severity=Severity.MAJEUR, section_id=section_id,
              quote=quote, problem="Contradiction", suggestion="Corriger"),
        Issue(category=Category.STRUCTURE, severity=Severity.MINEUR, problem="Global"),
    ])


def test_annotate_docx():
    import docx
    _, data = load(DOCX)
    out = annotate("docx", data, _report("B3", "92 % des étudiants sont satisfaits"))
    d = docx.Document(io.BytesIO(out))
    texts = [c.text for c in d.comments]
    assert len(texts) == 3
    assert any("Contradiction" in t for t in texts)


def test_annotate_pptx():
    from pptx import Presentation
    _, data = load(PPTX)
    out = annotate("pptx", data, _report("S5", "210 M€"))
    prs = Presentation(io.BytesIO(out))
    slides = list(prs.slides)
    assert len(slides) == 7
    assert "Score qualité" in slides[0].shapes[0].text_frame.text
    assert "Contradiction" in slides[5].notes_slide.notes_text_frame.text
    assert any(s.name == "Relecture IA" for s in slides[5].shapes)


def test_annotate_pdf():
    import pymupdf
    _, data = load(PDF)
    out = annotate("pdf", data, _report("P2", "35 membres actifs"))
    pdf = pymupdf.open(stream=out, filetype="pdf")
    kinds = [a.type[1] for a in pdf[1].annots()]
    assert "Highlight" in kinds
    assert len(list(pdf[0].annots())) >= 2  # summary + document-level issue


# ---------------------------------------------------------------- IJC-specific charter
def _ijc_like_deck() -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def box(slide, text, x, y, w=6, name=None, size=14):
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(0.5))
        if name:
            tb.name = name
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = text
        r.font.name = "Raleway"
        r.font.size = Pt(size)
        return tb

    cover = prs.slides.add_slide(blank)
    box(cover, "Mission fictive", 1, 2, name="Titre 1", size=40)
    divider = prs.slides.add_slide(blank)
    box(divider, "Partie 1 : profil", 2, 3, size=40)
    empty = prs.slides.add_slide(blank)
    box(empty, "Question sans contenu ?", 0.9, 0.3, name="Title 4", size=24)
    off = prs.slides.add_slide(blank)
    box(off, "Type d'entreprise", 0.9, 0.3, w=8, name="Title 4", size=24)
    box(off, "305 respondents : 72 % en grande entreprise et 20 % en startup selon "
             "l'enquête", 0.9, 2, w=8)
    box(off, "Légende qui déborde", 12.5, 6.5, w=3)
    end = prs.slides.add_slide(blank)
    box(end, "THANK YOU!", 3, 3, size=60)
    import io as _io
    out = _io.BytesIO()
    prs.save(out)
    return out.getvalue()


def test_ijc_charter_checks():
    from ijc_quality.parsers import parse_document
    doc = parse_document("deck.pptx", _ijc_like_deck())
    assert doc.sections[2].title == "Question sans contenu ?"  # title from shape name
    assert doc.sections[1].is_divider
    assert doc.sections[3].off_slide == ["Légende qui déborde"]
    issues, _ = check_visual(doc)
    problems = " | ".join(i.problem for i in issues)
    assert "dépassent du cadre" in problems
    assert "sans contenu (titre seul) : Slide 3." in problems
    assert "Logo IJC absent sur 2 slide(s)" in problems  # divider excluded
    assert "Format de slide" not in problems  # 16:9 is fine


def test_prompt_includes_ijc_model():
    doc, _ = load(PPTX)
    prompt = build_user_prompt(doc, [], quality_grid())
    assert "<modele_livrable_ijc>" in prompt and "base de répondants" in prompt.lower()
