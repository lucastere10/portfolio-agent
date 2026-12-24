"""What the model reads: the site's words, in the language of the answer."""

from __future__ import annotations

import re

import pytest

from src.adk.instruction import _build_base_instruction
from src.knowledge_base.context import (
    build_overview_context,
    build_profile_context,
    format_entry_details,
    site_path,
)
from src.knowledge_base.loader import get_all, get_by_id
from src.orchestration.chat_handler import _minimal_fallback
from src.tools.search import get_portfolio_overview_matches, search_projects

_LINK = re.compile(r"(?<!\w)/(?:en/)?(?:work|projects|labs)/[a-z0-9-]+")


def test_every_entry_has_portuguese_text():
    for entry in get_all():
        assert entry.pt.title, entry.id
        assert entry.pt.summary, entry.id


def test_details_follow_the_language():
    entry = get_by_id("ai-agents-adk")
    assert entry is not None
    pt = format_entry_details(entry, "pt")
    en = format_entry_details(entry, "en")
    assert "Agentes de IA com ADK" in pt and "(/work/ai-agents-adk)" in pt
    assert "AI agents with ADK" in en and "(/en/work/ai-agents-adk)" in en
    assert entry.summary not in pt


def test_main_entry_names_every_technology():
    for entry in get_all():
        details = format_entry_details(entry, "en")
        for technology in entry.technologies:
            assert technology in details, f"{entry.id}: {technology}"


def test_overview_links_follow_the_language():
    matches = get_portfolio_overview_matches(limit=5)
    assert "(/en/" in build_overview_context(matches, "en", None)
    assert "(/en/" not in build_overview_context(matches, "pt", None)


def test_site_path():
    assert site_path("/contact", "pt") == "/contact"
    assert site_path("/contact", "en") == "/en/contact"


def test_fallback_points_to_a_page():
    primary = search_projects("Stripe webhooks", limit=1)[0]
    assert "(/work/payment-integration-platform)" in _minimal_fallback("pt", primary)
    assert "(/en/work/payment-integration-platform)" in _minimal_fallback("en", primary)


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_prompts_only_link_to_pages_that_exist(lang: str):
    slugs = {e.slug for e in get_all()}
    text = _build_base_instruction() + build_profile_context(lang)
    for link in _LINK.findall(text):
        assert link.removeprefix("/en") in slugs, link
