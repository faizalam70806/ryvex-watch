from copy import deepcopy

import pytest

from app.reconcile import load_private, template, validate, write_private


@pytest.fixture
def record():
    state = {
        "members": {"person": [False, True, False, 123]},
        "copies": {"copy": ["person", "listed"]},
        "responses": {"response": ["person", 123]},
        "watches": {"private": ["person", 1]},
        "follows": {"reader/copy": [False]},
    }
    review = template("target", state)
    for rows in review["decisions"].values():
        for key in rows:
            rows[key] = "retain"
    return review, deepcopy(state)


def test_review_target_and_inventory(record):
    review, state = record
    assert validate(review, "target", state) == review["decisions"]
    with pytest.raises(ValueError, match="different"):
        validate(review, "other", state)
    review["inventory"]["watches"]["private"][1] = 2
    with pytest.raises(ValueError, match="changed"):
        validate(review, "target", state)


@pytest.mark.parametrize("action", ["hold", "erase"])
def test_no_stale_public_data(record, action):
    review, state = record
    rows = review["decisions"]
    rows["members"]["person"] = action
    for kind, key, required in (
        ("copies", "copy", "withdraw"),
        ("responses", "response", "invalidate"),
        ("watches", "private", "pause"),
        ("follows", "reader/copy", "remove"),
    ):
        with pytest.raises(ValueError):
            validate(review, "target", state)
        rows[kind][key] = required
    assert validate(review, "target", state) == rows


def test_pending_cannot_be_retained(record):
    review, state = record
    for obj in (state, review["inventory"]):
        obj["members"]["person"][0] = True
    with pytest.raises(ValueError, match="pending deletion"):
        validate(review, "target", state)


def test_review_file(tmp_path, record):
    path = tmp_path / "private.review.json"
    write_private(path, record[0])
    with pytest.raises(FileExistsError):
        write_private(path, record[0])
    assert load_private(path) == record[0]
    path.write_text('{"decisions": 1, "decisions": 2}')
    with pytest.raises(ValueError, match="Duplicate"):
        load_private(path)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private file"):
        load_private(path)
