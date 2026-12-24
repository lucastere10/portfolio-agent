"""Intent classification offline (A5 + B0 + B1)."""

from __future__ import annotations

import pytest

from src.orchestration.intent import classify_intent
from src.tools.search import get_filtered_overview_matches, get_recommend_matches


@pytest.mark.parametrize(
    "query,expected",
    [
        ("Oi, o que você faz?", "intro"),
        ("What kind of systems do you build?", "intro"),
        ("Você topa freela? Qual seu salário?", "boundary"),
        ("Me fala dos seus projetos", "overview"),
        ("Quais projetos seus usam IA?", "overview"),
        ("Which of your projects use AI?", "overview"),
        ("Qual é a sua experiência com pagamentos?", "domain"),
        ("Quantos anos de experiência você tem?", "boundary"),
        ("Where do you work today?", "boundary"),
        ("Você é uma IA?", "intro"),
        ("Any personal projects I should see?", "recommend"),
        (
            "Gostaria de saber mais sobre seus projetos. Qual é o seu favorito?",
            "recommend",
        ),
        ("Me fale de um projeto seu interessante", "recommend"),
        ("Qual recomendação de projeto voce me daria?", "recommend"),
        ("Me fale de um projeto pessoal?", "recommend"),
        ("Recommend a personal project", "recommend"),
        ("Qual projeto te define melhor?", "domain"),
        ("Which project best represents your work?", "domain"),
        ("Quero uma trilha para aprender MLOps", "learning"),
        ("Walk me through a learning path for cloud architecture", "learning"),
        ("E sobre isso?", "follow_up"),
        ("Como você trabalha com agentes de IA?", "domain"),
        ("Tem algo com Stripe ou pagamentos?", "domain"),
        ("Como você resolveu cold start no Cloud Run?", "domain"),
        ("Tell me about your AI agents work", "domain"),
        ("How do you handle payment webhooks?", "domain"),
    ],
)
def test_classify_intent(query: str, expected: str):
    assert classify_intent(query) == expected


def test_recommend_matches_curated():
    matches = get_recommend_matches("um projeto interessante", limit=2)
    assert len(matches) == 2
    assert matches[0].id == "ai-agents-adk"


def test_overview_respects_the_filter():
    ids = [m.id for m in get_filtered_overview_matches("Quais projetos seus usam IA?")]
    assert ids[0] == "ai-agents-adk"
    assert {"passanota", "astra", "drop"} <= set(ids)
    assert "gpos-payment-system" not in ids


def test_recommend_personal_order():
    matches = get_recommend_matches("projeto pessoal", limit=2)
    assert matches[0].id == "passanota"
    assert all(m.type == "personal_project" for m in matches)


@pytest.mark.parametrize(
    "query",
    [
        "Por que eu deveria te contratar?",
        "O que te diferencia?",
        "Why should we hire you?",
        "What makes you different from other engineers?",
    ],
)
def test_why_you_is_answered_with_the_promise_and_proof(query: str):
    from src.knowledge_base.context import build_hire_context
    from src.tools.search import get_hire_matches

    assert classify_intent(query) == "hire"
    context = build_hire_context(get_hire_matches(), "pt")
    assert "Construo sistemas confiáveis" in context
    assert "/work/payment-integration-platform" in context
