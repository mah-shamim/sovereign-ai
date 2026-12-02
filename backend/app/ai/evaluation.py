"""Deterministic, model-agnostic RAG evaluation metrics.

This measures answer/source behavior; it is not a financial-model validation.
"""
import re

def evaluate_case(answer: str, expected_terms: list[str], source_ids: list[str],
                  required_source_ids: list[str] | None = None) -> dict:
    text = (answer or "").casefold()
    terms = [term.casefold() for term in expected_terms if term.strip()]
    matched = sum(1 for term in terms if term in text)
    citations = set(re.findall(r"\[S(\d+)\]", answer or ""))
    source_labels = {str(i + 1) for i, _ in enumerate(source_ids)}
    required = {str(source_ids.index(source_id) + 1) for source_id in (required_source_ids or []) if source_id in source_ids}
    valid_citations = citations & source_labels
    return {
        "term_recall": matched / len(terms) if terms else 1.0,
        "citation_precision": len(valid_citations) / len(citations) if citations else (1.0 if not required else 0.0),
        "required_source_coverage": len(required & valid_citations) / len(required) if required else 1.0,
        "has_abstention": any(x in text for x in ("insufficient evidence", "তথ্য অপর্যাপ্ত", "জানা নেই")),
    }

def aggregate(results: list[dict]) -> dict:
    if not results:
        return {"cases": 0, "mean_term_recall": 0.0, "mean_citation_precision": 0.0,
                "mean_required_source_coverage": 0.0, "abstention_rate": 0.0}
    n = len(results)
    return {
        "cases": n,
        "mean_term_recall": round(sum(r["term_recall"] for r in results) / n, 4),
        "mean_citation_precision": round(sum(r["citation_precision"] for r in results) / n, 4),
        "mean_required_source_coverage": round(sum(r["required_source_coverage"] for r in results) / n, 4),
        "abstention_rate": round(sum(1 for r in results if r["has_abstention"]) / n, 4),
    }
