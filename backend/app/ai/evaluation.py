"""Deterministic, model-agnostic RAG evaluation metrics.

This measures answer/source behavior; it is not a financial-model validation.
"""
import re

_CITATION_TOKEN = re.compile(r"\\[([^\\]]*)\\]")


def evaluate_case(answer: str, expected_terms: list[str], source_ids: list[str],
                  required_source_ids: list[str] | None = None) -> dict:
    """Score expected terms and citation integrity against an explicit source set.

    Invalid/unknown citation tokens remain in the precision denominator. Unknown
    required sources and duplicate source identifiers are input errors rather
    than silently weakening the evaluation.
    """
    answer_text = answer or ""
    if len(set(source_ids)) != len(source_ids):
        raise ValueError("source_ids must be unique")
    source_labels = {f"S{i + 1}" for i in range(len(source_ids))}
    source_to_label = {source_id: f"S{i + 1}" for i, source_id in enumerate(source_ids)}

    required_ids = list(required_source_ids or [])
    if len(set(required_ids)) != len(required_ids):
        raise ValueError("required_source_ids must be unique")
    unknown_required = set(required_ids) - set(source_to_label)
    if unknown_required:
        raise ValueError("required_source_ids contains unknown source IDs")

    folded_answer = answer_text.casefold()
    terms = [term.casefold() for term in expected_terms if term and term.strip()]
    matched = sum(1 for term in terms if term in folded_answer)

    # Count every citation-shaped bracket token, not just valid [S<number>]
    # references, so malformed tokens cannot disappear from the denominator.
    citation_tokens = _CITATION_TOKEN.findall(answer_text)
    valid_citations = {
        token for token in citation_tokens
        if re.fullmatch(r"S[1-9][0-9]*", token) and token in source_labels
    }
    required_labels = {source_to_label[source_id] for source_id in required_ids}
    citation_precision = (
        len(valid_citations) / len(citation_tokens)
        if citation_tokens else (1.0 if not required_labels else 0.0)
    )
    return {
        "term_recall": matched / len(terms) if terms else 1.0,
        "citation_precision": citation_precision,
        "required_source_coverage": (
            len(required_labels & valid_citations) / len(required_labels)
            if required_labels else 1.0
        ),
        "has_abstention": any(
            marker in folded_answer
            for marker in ("insufficient evidence", "তথ্য অপর্যাপ্ত", "জানা নেই")
        ),
        "citation_count": len(citation_tokens),
        "invalid_citation_count": len(citation_tokens) - len(valid_citations),
    }


def aggregate(results: list[dict]) -> dict:
    if not results:
        return {
            "cases": 0,
            "mean_term_recall": 0.0,
            "mean_citation_precision": 0.0,
            "mean_required_source_coverage": 0.0,
            "invalid_citations": 0,
        }
    n = len(results)
    return {
        "cases": n,
        "mean_term_recall": round(sum(r["term_recall"] for r in results) / n, 4),
        "mean_citation_precision": round(sum(r["citation_precision"] for r in results) / n, 4),
        "mean_required_source_coverage": round(
            sum(r["required_source_coverage"] for r in results) / n, 4
        ),
        "invalid_citations": sum(r.get("invalid_citation_count", 0) for r in results),
    }
