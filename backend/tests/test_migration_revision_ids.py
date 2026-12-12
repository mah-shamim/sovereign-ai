from pathlib import Path
import ast


def test_alembic_revision_ids_fit_version_num_column():
    versions = Path(__file__).parents[1] / "migrations" / "versions"
    revisions = []
    for path in versions.glob("*.py"):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "revision":
                        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                            revisions.append((path.name, node.value.value))
    assert revisions, "No Alembic revision IDs were discovered"
    too_long = [(name, revision, len(revision)) for name, revision in revisions if len(revision) > 32]
    assert not too_long, f"Alembic revision IDs exceed alembic_version.version_num VARCHAR(32): {too_long}"
    values = [revision for _, revision in revisions]
    assert len(values) == len(set(values)), "Duplicate Alembic revision IDs found"
