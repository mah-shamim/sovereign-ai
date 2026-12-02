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
