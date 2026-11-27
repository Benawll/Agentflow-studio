"""Unit tests for Query domain entity."""

import pytest

from agentflow.domain.entities import Query
from agentflow.domain.exceptions import InvalidQueryError


def test_query_creation_defaults() -> None:
    query = Query(text="What is Reciprocal Rank Fusion?")
    assert query.text == "What is Reciprocal Rank Fusion?"
    assert query.top_k == 5


@pytest.mark.parametrize("bad_text", ["", "   "])
def test_query_rejects_empty_text(bad_text: str) -> None:
    with pytest.raises(InvalidQueryError, match="text"):
        Query(text=bad_text)


@pytest.mark.parametrize("bad_top_k", [0, -1, 51])
def test_query_rejects_out_of_bounds_top_k(bad_top_k: int) -> None:
    with pytest.raises(InvalidQueryError, match="top_k"):
        Query(text="Valid query", top_k=bad_top_k)
