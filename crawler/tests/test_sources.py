import httpx
import pytest
from conftest import doc, result

from app.domain.catalog import DEFAULT, Plan, constraint
from app.domain.evaluate import evaluate
from app.sources.pypi import SourceError, fetch


@pytest.mark.parametrize(
    "file,expected",
    [
        ("1.0-py3-none-any.whl", "match"),
        ("1.0-cp312-abi3-win_arm64.whl", "match"),
        ("1.0-cp315-cp315t-win_arm64.whl", "gap"),
        ("1.0-cp315-cp315-win_amd64.whl", "gap"),
        ("1.0.tar.gz", "gap"),
        (("1.0-py3-none-any.whl", {"requires-python": ">=3.16"}), "excluded"),
        (("1.0-py3-none-any.whl", {"requires-python": "???!"}), "unknown"),
        (("1.0-py3-none-any.whl", {"yanked": ""}), "withdrawn"),
    ],
)
def test_tag_verdicts(file, expected):
    assert evaluate(result(file).facts, DEFAULT)["status"] == expected


def test_version_selection():
    facts = result(
        "1.0-py3-none-any.whl",
        "2.0.tar.gz",
        "3.0rc1-py3-none-any.whl",
        ("2.1-py3-none-any.whl", {"yanked": "withdrawn"}),
    ).facts
    assert evaluate(facts, DEFAULT)["status"] == "gap"
    assert evaluate(facts, DEFAULT, "==2.1")["status"] == "withdrawn"
    assert evaluate(facts, DEFAULT, ">=1,<2")["version"] == "1.0"
    assert evaluate(facts, DEFAULT, ">=9")["status"] == "unavailable"


@pytest.mark.parametrize(
    "value",
    ["!=1", "==1.*", ">4,<2", ">1,>2", "<4,==3", "file:///tmp/a", "=*", "@https://test", "~=1.2"],
)
def test_constraints(value):
    with pytest.raises(ValueError):
        constraint(value)


def test_public_names():
    with pytest.raises(ValueError):
        Plan.parse({"name": "a", "target": DEFAULT, "rules": {"http://test": ""}})
    with pytest.raises(ValueError):
        Plan.parse({"name": "a", "target": DEFAULT, "rules": {"NumPy": "", "numpy": ""}})
    assert Plan.parse({"name": "a", "target": DEFAULT, "rules": {"Pygame_CE": ""}}).rules == {
        "pygame-ce": ""
    }


def test_conditional():
    def handle(r):
        assert str(r.url) == "https://pypi.org/simple/numpy/"
        assert r.headers["If-None-Match"] == "foo"
        return httpx.Response(304)

    with httpx.Client(transport=httpx.MockTransport(handle)) as c:
        assert fetch("numpy", "foo", c).facts is None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(302, headers={"location": "http://example.org"}),
        httpx.Response(200, text="invalid"),
        httpx.Response(
            200,
            json=doc("2.0.tar.gz", name="foo"),
            headers={"content-type": "application/vnd.pypi.simple.v1+json"},
        ),
        httpx.Response(429, headers={"Retry-After": "120"}),
    ],
)
def test_response_guards(response):
    with httpx.Client(transport=httpx.MockTransport(lambda r: response)) as c:
        with pytest.raises(SourceError) as exc:
            fetch("numpy", None, c)
        if response.status_code == 429:
            assert exc.value.retry == 120


@pytest.mark.parametrize("bad", [{"upload-time": []}, {"requires-python": False}, {"yanked": None}])
def test_reject_ambiguous_metadata(bad):
    response = httpx.Response(
        200,
        json=doc(("1.0-py3-none-any.whl", bad)),
        headers={"content-type": "application/vnd.pypi.simple.v1+json"},
    )
    with (
        httpx.Client(transport=httpx.MockTransport(lambda r: response)) as client,
        pytest.raises(SourceError),
    ):
        fetch("numpy", None, client)


def test_bad_etag_is_ignored():
    response = httpx.Response(
        200,
        json=doc("1.0.tar.gz"),
        headers={"content-type": "application/vnd.pypi.simple.v1+json", "etag": "x" * 300},
    )
    with httpx.Client(transport=httpx.MockTransport(lambda r: response)) as client:
        assert fetch("numpy", None, client).etag is None
