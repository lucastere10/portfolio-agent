"""B0 name aliases / fuzzy resolve."""

from __future__ import annotations

import pytest

from src.tools.name_resolve import enrich_query_with_resolved_name, resolve_catalog_id
from src.tools.search import search_projects


@pytest.mark.parametrize(
    "query,expected_id",
    [
        ("knowlage hubb", "astra"),
        ("oknowlage uhb", "astra"),
        ("KnowledgeHub", "astra"),
        ("astra", "astra"),
        ("passa nota", "passanota"),
        ("drop", "drop"),
        ("Como funciona o agente deste site?", "portfolio-agent"),
        ("Como o MCP Toolbox controla o acesso?", "ai-agents-adk"),
        ("Mostra um lab sobre MCP", "mcp-explorer"),
        ("E com PIX?", "gpos-payment-system"),
        ("Fluxo de pessoas", "computer-vision-analytics"),
    ],
)
def test_resolve_catalog_id(query: str, expected_id: str):
    assert resolve_catalog_id(query) == expected_id


def test_alias_matches_whole_words_only():
    assert resolve_catalog_id("Como funciona o PixiJS no Quark?") != "gpos-payment-system"


def test_enrich_appends_id():
    enriched = enrich_query_with_resolved_name("knowlage hubb")
    assert "astra" in enriched


def test_search_typo_knowledgehub_primary():
    matches = search_projects(enrich_query_with_resolved_name("knowlage hubb"), limit=3)
    assert matches
    assert matches[0].id == "astra" or any(m.id == "astra" for m in matches)
