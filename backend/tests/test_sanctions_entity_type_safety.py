from app.services.sanctions_screening import entity_type_matches


def test_screening_only_compares_like_for_like_entity_types():
    assert entity_type_matches("person", "person")
    assert entity_type_matches("organization", "organization")
    assert entity_type_matches("vessel", "vessel")
    assert entity_type_matches("aircraft", "aircraft")
    assert not entity_type_matches("person", "organization")
    assert not entity_type_matches("vessel", "aircraft")
    assert not entity_type_matches("organization", "person")


def test_unknown_records_are_not_silently_matched_to_people_or_companies():
    assert not entity_type_matches("person", "unknown")
    assert not entity_type_matches("organization", "unknown")
    assert entity_type_matches("other", "unknown")
