from app.ai.evaluation import aggregate, evaluate_case

def test_evaluation_scores_expected_terms_and_citations():
    score = evaluate_case("Revenue was 12 [S1].", ["revenue", "12"], ["doc-a"], ["doc-a"])
    assert score["term_recall"] == 1.0
    assert score["citation_precision"] == 1.0
    assert score["required_source_coverage"] == 1.0

def test_evaluation_penalizes_invalid_citation():
    score = evaluate_case("Answer [S9].", ["answer"], ["doc-a"])
    assert score["citation_precision"] == 0.0

def test_aggregate_empty_and_nonempty():
    assert aggregate([])["cases"] == 0
    report = aggregate([evaluate_case("নীতিমালা [S1]", ["নীতিমালা"], ["d"])])
    assert report["mean_term_recall"] == 1.0


def test_evaluation_counts_malformed_and_unknown_citation_tokens():
    score = evaluate_case("Supported [S1], malformed [Sx], unknown [S9].", [], ["doc-a"])
    assert score["citation_count"] == 3
    assert score["invalid_citation_count"] == 2
    assert score["citation_precision"] == 1 / 3


def test_evaluation_rejects_unknown_required_source_instead_of_ignoring_it():
    import pytest
    with pytest.raises(ValueError, match="unknown source"):
        evaluate_case("Answer [S1]", [], ["doc-a"], ["missing-doc"])


def test_evaluation_rejects_duplicate_source_ids():
    import pytest
    with pytest.raises(ValueError, match="unique"):
        evaluate_case("Answer [S1]", [], ["doc-a", "doc-a"])


def test_evaluation_rejects_duplicate_required_source_ids():
    import pytest
    with pytest.raises(ValueError, match="unique"):
        evaluate_case("Answer [S1]", [], ["doc-a"], ["doc-a", "doc-a"])


def test_aggregate_reports_total_invalid_citations():
    a = evaluate_case("Answer [S1] [S9]", [], ["doc-a"])
    b = evaluate_case("তথ্য অপর্যাপ্ত [Sx]", [], ["doc-b"])
    report = aggregate([a, b])
    assert report["invalid_citations"] == 2
