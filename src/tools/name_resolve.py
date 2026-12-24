"""Resolve catalog entry ids from typos / aliases (B0) — lexical, no embeddings."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from src.knowledge_base.loader import get_all

# Canonical id → accepted spellings / nicknames (lowercase)
_ALIASES: dict[str, tuple[str, ...]] = {
    "astra": (
        "astra",
        "astra newsletter",
        "astra-newsletter",
        "knowledgehub",
        "knowledge hub",
        "knowledge-hub",
        "knowlage",
        "knowlage hub",
        "knowlage hubb",
        "oknowlage",
        "oknowlage uhb",
        "khub",
        "newsletter",
    ),
    "passanota": (
        "passa nota",
        "passa-nota",
        "passanotta",
        "pasanota",
    ),
    "drop": ("drop analytics",),
    "quark": ("quark sim", "quark simulation"),
    "portfolio-agent": (
        "agente do portfólio",
        "agente do portfolio",
        "agente deste site",
        "agente do site",
        "agente desse site",
        "portfolio agent",
        "site agent",
        "agent on this site",
        "agent for this site",
        "este agente",
        "this agent",
        "como você foi feito",
        "como você foi construído",
        "how were you built",
        "how were you made",
    ),
    "ai-agents-adk": (
        "adk",
        "ai agents",
        "agentes adk",
        "agentes de ia",
        "mcp toolbox",
    ),
    "ai-delivery-workspace": (
        "workspace de delivery",
        "delivery workspace",
    ),
    "mcp-explorer": ("mcp", "mcp explorer", "mcp lab"),
    "payment-integration-platform": (
        "stripe",
        "payment platform",
        "plataforma de pagamento",
    ),
    "gpos-payment-system": ("pix", "mtls", "gpos"),
    "computer-vision-analytics": (
        "fluxo de pessoas",
        "people flow",
        "visão computacional",
        "computer vision",
    ),
    "budget-diarization-platform": (
        "orçamento por dia",
        "orçamento mensal",
        "monthly budget",
        "diarização",
    ),
    "transactional-email-microservice": (
        "email transacional",
        "email por fila",
        "transactional email",
        "microsserviço de email",
    ),
    "service-licensing-system": ("licenciamento", "licensing"),
}

_FUZZY_THRESHOLD = 0.72


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-záéíóúàãõâêîôûç0-9\s\-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def resolve_catalog_id(query: str) -> str | None:
    """Return a catalog entry id if the query looks like a (typo'd) name."""
    normalized = _normalize(query)
    if not normalized or len(normalized) < 3:
        return None

    # The query names an item: whole words, so "pix" does not match "pixijs".
    for entry_id, aliases in _ALIASES.items():
        for alias in aliases:
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", normalized):
                return entry_id
    # The query is the beginning or a piece of a name.
    for entry_id, aliases in _ALIASES.items():
        if any(normalized in alias for alias in aliases):
            return entry_id

    catalog = get_all()
    best_id: str | None = None
    best_ratio = 0.0
    for entry in catalog:
        candidates = {
            _normalize(entry.id.replace("-", " ")),
            _normalize(entry.id),
            _normalize(entry.title),
            _normalize(entry.pt.title),
            _normalize(entry.slug.split("/")[-1] if entry.slug else ""),
        }
        for cand in candidates:
            if not cand:
                continue
            ratio = SequenceMatcher(None, normalized, cand).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_id = entry.id
            # also compare compact forms (no spaces)
            compact_q = normalized.replace(" ", "").replace("-", "")
            compact_c = cand.replace(" ", "").replace("-", "")
            if compact_q and compact_c:
                r2 = SequenceMatcher(None, compact_q, compact_c).ratio()
                if r2 > best_ratio:
                    best_ratio = r2
                    best_id = entry.id

    if best_id and best_ratio >= _FUZZY_THRESHOLD:
        return best_id
    return None


def enrich_query_with_resolved_name(query: str) -> str:
    """If query resolves to a catalog id, append it to strengthen lexical search."""
    resolved = resolve_catalog_id(query)
    if not resolved:
        return query
    if resolved.replace("-", " ") in query.lower() or resolved in query.lower():
        return query
    return f"{query} {resolved}"
