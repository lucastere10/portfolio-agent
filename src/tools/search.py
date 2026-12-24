"""
Portfolio recommendation engine — weighted Jaccard scoring over pre-loaded catalog.

All catalog data is read from memory; no file I/O per request.
"""

from __future__ import annotations

import re
from typing import Optional

from src.domain.models import KBEntry, ProjectMatch
from src.knowledge_base.indexes import get_indexes
from src.knowledge_base.loader import get_all, get_by_id
from src.orchestration.hints import (
    BROWSE_PHRASES_EN,
    BROWSE_PHRASES_PT,
    HIRE_PROOF_ORDER,
    LAB_HINTS,
    OVERVIEW_ORDER,
    PERSONAL_BROWSE_HINTS,
    PERSONAL_ORDER,
    RECOMMEND_CURATED_ORDER,
)

_STOPWORDS = {
    "a", "as", "o", "os", "e", "em", "de", "do", "da", "dos", "das",
    "um", "uma", "para", "por", "com", "que", "se", "na", "no", "nas",
    "nos", "ao", "aos", "quero", "ver", "gostaria", "me", "você", "eu",
    "como", "sobre", "mais", "muito", "bem", "favor", "mostrar", "mostre",
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with",
    "is", "are", "was", "were", "have", "has", "had", "do", "does", "did",
    "will", "would", "could", "should", "i", "want", "show", "see", "like",
    "can", "you", "my", "what", "tell", "about",
    # "Tempo" is also the weather, and no page is about time.
    "tempo",
}

_DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "AI Agents": [
        "ia", "ai", "agente", "agentes", "agent", "agents", "automação",
        "automacao", "llm", "gpt", "vertex", "adk", "inteligência",
        "inteligencia", "artificial", "machine", "learning", "ml", "nlp",
        "orquestração", "orquestracao", "orchestration", "generativo",
        "generative", "mcp",
    ],
    "Cloud Architecture": [
        "cloud", "nuvem", "gcp", "google", "run", "bigquery", "pubsub",
        "kubernetes", "k8s", "serverless", "escalabilidade", "scale",
        "infra", "infraestrutura", "arquitetura", "architecture",
    ],
    "Payment Systems": [
        "pagamento", "pagamentos", "payment", "payments", "stripe", "pix",
        "fintech", "assinatura", "checkout", "billing", "cobrar",
        "cobranca", "transação", "transacao", "financial", "financeiro",
        "cartão", "cartao", "card", "mtls",
    ],
    "Backend Engineering": [
        "backend", "api", "microsserviço", "microsserviços", "microservice",
        "microservices", "queue", "queues", "fila", "filas", "mensageria", "messaging",
        "email", "rabbit", "rabbitmq", "servidor", "server", "rest", "http",
        "servico", "serviço", "fastapi", "dotnet", "csharp",
    ],
    "Computer Vision": [
        "visão", "visao", "vision", "câmera", "camera", "yolo", "opencv",
        "detecção", "deteccao", "computer", "imagem", "image", "video",
        "tracking", "rastreamento",
    ],
    "MLOps & Data Pipelines": [
        "mlops", "ml", "dag", "pipeline", "drift", "modelo", "model",
        "training", "treino", "deploy", "deployment", "monitoramento",
        "monitoring", "machine", "learning", "airflow", "bigquery",
    ],
    "CI/CD": [
        "ci", "cd", "deploy", "pipeline", "retry", "failure", "dlq",
        "sre", "observabilidade", "observability", "confiabilidade",
        "reliability", "resilience", "incident",
    ],
    "Artificial Life & Simulation": [
        "simulation", "simulação", "simulacao", "simulator", "simulador",
        "neuroevolution", "neuroevolução", "neuroevolucao", "genetic",
        "genética", "genetica", "algorithm", "algoritmo", "evolution",
        "evolução", "evolucao", "artificial", "life", "vida", "quark",
        "pixijs", "pixi", "emergent", "emergente", "creature", "criatura",
        "neural", "network", "rede", "neural", "alife", "ecosystem",
        "ecossistema", "predation", "predação", "predacao",
    ],
    "FinTech / Expense Management": [
        "passanota", "receipt", "receipts", "invoice", "invoices", "fiscal",
        "nota", "notas", "nf-e", "nfe", "expense", "expenses", "fintech",
        "supabase", "pgvector", "cupom", "cupons", "gasto", "gastos",
        "cost", "costs", "spend", "spending", "brazil", "brazilian",
        "controle", "despesa", "despesas", "nota-fiscal", "recibo",
    ],
    "Data Analytics / AI": [
        "drop", "analytics", "análise", "analise", "spreadsheet", "planilha",
        "csv", "excel", "xlsx", "json", "dataset", "datasets", "dados", "data",
        "dashboard", "dashboards", "chart", "charts", "gráfico", "grafico",
        "insights", "insight", "pandas", "django", "eda", "profiling",
        "data-quality", "quality", "qualidade", "ml-recommendation",
        "visualization", "visualização", "visualizacao", "spreadsheet",
    ],
    "Personalized AI & Technology Intelligence": [
        "astra", "newsletter", "newsletters", "knowledgehub", "knowledge", "hub",
        "rss", "feed", "feeds", "recommendation", "recommendations",
        "personalization", "personalized", "personalizado", "curation",
        "curate", "curadoria", "articles", "article", "artigos", "artigo",
        "intelligence", "inteligência", "inteligencia", "resend", "prisma",
        "enrichment", "embedding", "embeddings", "ranking", "weekly", "daily",
        "tech-intelligence", "content", "conteúdo", "conteudo",
    ],
}


def _tokenize(text: str) -> set[str]:
    tokens = set(re.split(r"[^a-záéíóúàãõâêîôûç\d]+", text.lower()))
    return tokens - _STOPWORDS - {""}


# Endings of plurals in both languages, longest first.
_PLURALS = (("ões", "ão"), ("ães", "ão"), ("ais", "al"), ("eis", "el"), ("ies", "y"), ("ns", "m"))
_NOT_PLURAL = ("ss", "us", "is")


def _singular(token: str) -> str:
    """Rough singular, so that "filas" finds "fila". Both sides go through it."""
    if len(token) <= 3:
        return token
    for plural, singular in _PLURALS:
        if token.endswith(plural):
            return token[: -len(plural)] + singular
    if token.endswith("s") and not token.endswith(_NOT_PLURAL):
        return token[:-1]
    return token


def _fold(tokens: set[str]) -> set[str]:
    return {_singular(token) for token in tokens}


def _field_score(query_tokens: set[str], value: str | list, weight: float) -> float:
    if not value:
        return 0.0
    text = " ".join(str(v) for v in value) if isinstance(value, list) else str(value)
    field_tokens = _fold(_tokenize(text))
    query_tokens = _fold(query_tokens)
    if not field_tokens:
        return 0.0
    overlap = len(query_tokens & field_tokens)
    if overlap == 0:
        return 0.0
    return weight * overlap / (len(query_tokens) + len(field_tokens) - overlap + 1)


def _domain_bonus(query_tokens: set[str], domain: str) -> float:
    keywords = _DOMAIN_KEYWORDS.get(domain, [])
    if not keywords:
        return 0.0
    hits = len(_fold(query_tokens) & _fold(set(keywords)))
    return 0.45 * (hits / len(keywords)) if hits else 0.0


_KNOWN_PHRASES = (
    "cold start",
    "cold-start",
    "cloud run",
    "dead letter",
    "dead-letter",
    "mcp toolbox",
    "vertex ai",
)

_EXPERIENCE_SIGNALS = (
    "resolvi",
    "resolveu",
    "resolvido",
    "como você",
    "como voce",
    "how did you",
    "how do you",
    "i solved",
    "i handled",
    "no meu case",
    "no meu projeto",
    "in my project",
    "in production",
    "em produção",
    "em producao",
)


def _field_as_text(value: str | list) -> str:
    if not value:
        return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value)
    return str(value)


def _query_phrases(query: str) -> list[str]:
    """Unigram bigrams from query + known ops phrases present in the query."""
    lowered = query.lower()
    tokens = [
        t
        for t in re.split(r"[^a-záéíóúàãõâêîôûç\d]+", lowered)
        if t and t not in _STOPWORDS
    ]
    phrases: list[str] = []
    for i in range(len(tokens) - 1):
        phrases.append(f"{tokens[i]} {tokens[i + 1]}")
    for known in _KNOWN_PHRASES:
        if known in lowered and known not in phrases:
            phrases.append(known)
    # normalize hyphen variants
    if "cold-start" in lowered and "cold start" not in phrases:
        phrases.append("cold start")
    return phrases


def _phrase_score(phrases: list[str], value: str | list, weight: float) -> float:
    if not phrases or not value:
        return 0.0
    text = _field_as_text(value).lower()
    if not text:
        return 0.0
    hits = sum(1 for p in phrases if p in text)
    if hits == 0:
        return 0.0
    return weight * min(hits, 3)


def _is_experience_query(query: str) -> bool:
    lowered = query.lower()
    return any(s in lowered for s in _EXPERIENCE_SIGNALS)


def _experience_factor(query: str, entry: KBEntry) -> float:
    """Questions about experience favour real work, in proportion to the match."""
    if not _is_experience_query(query):
        return 1.0
    return {"project": 1.6, "lab": 0.8}.get(entry.type, 1.0)


def _tag_index_bonus(query_tokens: set[str], entry: KBEntry) -> float:
    """A tag few entries have says more about the question than a common one."""
    indexes = get_indexes()
    bonuses: list[float] = []
    for token in query_tokens:
        tagged = indexes.by_tag.get(token) or indexes.by_tag.get(_singular(token)) or []
        if any(e.id == entry.id for e in tagged):
            bonuses.append(1.5 if len(tagged) <= 2 else 0.35)
    return sum(sorted(bonuses, reverse=True)[:2])


def _intent_bonus(query: str, query_tokens: set[str], entry: KBEntry) -> float:
    """Boost entries when query intent clearly matches a domain (e.g. AI agents + GCP)."""
    lowered = query.lower()
    bonus = 0.0

    ai_signals = {"agente", "agentes", "agent", "agents", "ia", "ai", "llm", "adk", "mcp"}
    says_ai = {"ai", "ia"} & _tokenize(f"{entry.domain} {entry.tagline} {entry.pt.tagline}")
    if query_tokens & ai_signals and says_ai:
        bonus += 1.5
    if query_tokens & {
        "pagamento",
        "pagamentos",
        "payment",
        "payments",
        "stripe",
        "pix",
        "fintech",
    }:
        if "Payment" in entry.domain:
            bonus += 1.5
    # "Mensageria" is not a word the pages use: the technology says who has it.
    if _fold(query_tokens) & {"fila", "queue", "mensageria", "messaging", "rabbitmq"}:
        technologies = {t.lower() for t in entry.technologies}
        if "rabbitmq" in technologies:
            bonus += 2.5
        elif technologies & {"cloud tasks", "pub/sub"} and entry.type != "lab":
            bonus += 1.0
    if query_tokens & {"mlops", "pipeline", "drift"}:
        if "MLOps" in entry.domain or "Data" in entry.domain:
            bonus += 1.2

    sim_signals = {
        "quark",
        "simulation",
        "simulação",
        "simulacao",
        "neuroevolution",
        "evolution",
        "evolução",
        "evolucao",
        "artificial",
        "life",
        "alife",
        "genetic",
        "genética",
        "genetica",
        "pixijs",
        "emergent",
        "emergente",
    }
    if query_tokens & sim_signals and (
        "Simulation" in entry.domain or "Artificial" in entry.domain
    ):
        bonus += 2.0

    fintech_signals = {
        "passanota",
        "receipt",
        "receipts",
        "invoice",
        "invoices",
        "fiscal",
        "nota",
        "nf-e",
        "expense",
        "expenses",
        "fintech",
        "cupom",
        "spend",
        "gasto",
        "gastos",
        "despesa",
        "despesas",
        "recibo",
    }
    if query_tokens & fintech_signals and (
        "FinTech" in entry.domain or "Expense" in entry.domain
    ):
        bonus += 2.0

    analytics_signals = {
        "drop",
        "analytics",
        "análise",
        "analise",
        "spreadsheet",
        "planilha",
        "csv",
        "excel",
        "xlsx",
        "dataset",
        "datasets",
        "dados",
        "dashboard",
        "charts",
        "insights",
        "pandas",
        "django",
        "eda",
        "data-quality",
        "visualization",
        "visualização",
        "visualizacao",
    }
    if query_tokens & analytics_signals and (
        "Analytics" in entry.domain or "Data Analytics" in entry.domain
    ):
        bonus += 2.0

    newsletter_signals = {
        "astra",
        "newsletter",
        "newsletters",
        "knowledgehub",
        "rss",
        "feed",
        "feeds",
        "recommendation",
        "recommendations",
        "personalization",
        "personalized",
        "curation",
        "curate",
        "curadoria",
        "articles",
        "article",
        "ranking",
        "intelligence",
        "inteligência",
        "inteligencia",
        "weekly",
        "daily",
        "resend",
    }
    if query_tokens & newsletter_signals and (
        "Intelligence" in entry.domain or "Technology Intelligence" in entry.domain
    ):
        bonus += 2.0

    ai_phrases = (
        "agentes de ia",
        "agentes ia",
        "ai agents",
        "ai agent",
        "inteligência artificial",
    )
    if any(p in lowered for p in ai_phrases) and "AI" in entry.domain:
        bonus += 2.0

    # Ops phrase → production case
    if ("cold start" in lowered or "cold-start" in lowered) and entry.type == "project":
        blob = " ".join(
            [
                entry.summary,
                entry.context,
                _field_as_text(entry.challenges),
                entry.implementation,
            ]
        ).lower()
        if "cold start" in blob or "cold-start" in blob:
            bonus += 2.5

    return bonus


_TEXT_WEIGHTS = {
    "title": 4.0,
    "tagline": 3.0,
    "summary": 2.5,
    "demonstrates": 2.0,
    "context": 1.5,
    "implementation": 1.2,
    "decisions": 1.1,
    "challenges": 1.0,
    "learnings": 1.0,
    "tradeoffs": 1.0,
    "narrative": 1.0,
}

_PHRASE_WEIGHTS = {
    "challenges": 3.5,
    "implementation": 2.5,
    "learnings": 2.0,
    "decisions": 2.0,
    "summary": 1.5,
    "context": 1.5,
}


_MIN_SCORE = 0.3
_MIN_SHARE = 0.2


def _score_entry(query: str, query_tokens: set[str], entry: KBEntry) -> float:
    if not query_tokens and not _query_phrases(query):
        return 0.0

    phrases = _query_phrases(query)

    def values(field: str) -> list:
        """The field in both languages: questions come in either."""
        found = [getattr(entry, field), getattr(entry.pt, field)]
        if field == "decisions":
            return [[f"{d.title} {d.reasoning}" for d in ds] for ds in found]
        return found

    score = 0.0
    for field, weight in _TEXT_WEIGHTS.items():
        score += max(_field_score(query_tokens, v, weight) for v in values(field))
    score += _field_score(query_tokens, entry.domain, 2.0)
    score += _field_score(query_tokens, entry.technologies, 2.0)
    score += _field_score(query_tokens, entry.tags, 2.0)
    score += _field_score(query_tokens, entry.categories, 1.8)

    # Phrase hits on rich fields (high weight — fixes cold start vs cloud labs)
    for field, weight in _PHRASE_WEIGHTS.items():
        score += max(_phrase_score(phrases, v, weight) for v in values(field))
    score += _phrase_score(phrases, entry.technologies, 1.2)

    score += _domain_bonus(query_tokens, entry.domain)
    score += _intent_bonus(query, query_tokens, entry)
    score += _tag_index_bonus(query_tokens, entry)

    if entry.featured:
        score *= 1.05
    # Labs are simulations: real work leads unless the visitor asks for a lab.
    if entry.type == "lab" and not any(h in query.lower() for h in LAB_HINTS):
        score *= 0.8
    score *= _experience_factor(query, entry)

    return round(score, 4)


def _prefer_work_over_lab(
    query: str,
    scored: list[tuple[KBEntry, float]],
) -> list[tuple[KBEntry, float]]:
    """If experience query and lab barely leads a work case, promote the work entry."""
    if len(scored) < 2 or not _is_experience_query(query):
        return scored
    top_entry, top_score = scored[0]
    if top_entry.type != "lab" or top_score <= 0:
        return scored
    for i, (entry, score) in enumerate(scored[1:], start=1):
        if entry.type == "project" and score >= top_score * 0.85:
            # Swap to front
            rest = [scored[0]] + scored[1:i] + scored[i + 1 :]
            return [(entry, score)] + rest
    return scored


def domain_keyword_tokens() -> frozenset[str]:
    """All domain keyword tokens for intent / browse gating."""
    return frozenset(kw for keywords in _DOMAIN_KEYWORDS.values() for kw in keywords)


def is_portfolio_browse_query(query: str) -> bool:
    """Explicit portfolio listing only (B1) — no bare 'projeto' token shortcut."""
    lowered = query.lower().strip()
    if any(phrase in lowered for phrase in BROWSE_PHRASES_PT):
        return True
    if any(phrase in lowered for phrase in BROWSE_PHRASES_EN):
        return True
    return False


def _wants_personal_overview(query: str) -> bool:
    lowered = query.lower()
    return any(hint in lowered for hint in PERSONAL_BROWSE_HINTS)


def get_hire_matches() -> list[ProjectMatch]:
    """The cases that back what the site promises."""
    entries = (get_by_id(entry_id) for entry_id in HIRE_PROOF_ORDER)
    return [
        ProjectMatch(id=e.id, type=e.type, title=e.title, score=1.0, slug=e.slug)
        for e in entries
        if e is not None
    ]


def get_recommend_matches(query: str, limit: int = 2) -> list[ProjectMatch]:
    """Curated 1–2 entries for recommend intent (LLM narrates; no overview template)."""
    catalog = get_all()
    by_id = {e.id: e for e in catalog}
    lowered = query.lower()
    personal = any(h in lowered for h in PERSONAL_BROWSE_HINTS)
    order = PERSONAL_ORDER if personal else RECOMMEND_CURATED_ORDER
    ordered: list[KBEntry] = []
    for pid in order:
        if pid in by_id:
            ordered.append(by_id[pid])
        if len(ordered) >= limit:
            break
    return [
        ProjectMatch(id=e.id, type=e.type, title=e.title, score=1.0, slug=e.slug)
        for e in ordered
    ]


def get_portfolio_overview_matches(
    limit: int = 6,
    *,
    personal_only: bool = False,
) -> list[ProjectMatch]:
    """Return catalog overview matches with uniform score for browse queries."""
    catalog = get_all()
    by_id = {e.id: e for e in catalog}

    order = PERSONAL_ORDER if personal_only else OVERVIEW_ORDER
    ordered = [by_id[pid] for pid in order if pid in by_id]
    if not personal_only:
        rest = [e for e in catalog if e.id not in OVERVIEW_ORDER]
        rest.sort(key=lambda e: (e.type == "lab", not e.featured, e.title))
        ordered.extend(rest)

    return [
        ProjectMatch(id=e.id, type=e.type, title=e.title, score=1.0, slug=e.slug)
        for e in ordered[:limit]
    ]


def get_filtered_overview_matches(query: str, limit: int = 6) -> list[ProjectMatch]:
    """Cases and products that clearly fit "which projects use X", in site order."""
    found = [m for m in search_projects(query, limit=20) if m.type != "lab"]
    if not found:
        return []
    fit = [m for m in found if m.score >= found[0].score * 0.35][:limit]
    rank = {pid: i for i, pid in enumerate(OVERVIEW_ORDER)}
    return sorted(fit, key=lambda m: rank.get(m.id, len(rank)))


def search_projects(
    query: str,
    limit: int = 10,
    filter_type: str = "all",
) -> list[ProjectMatch]:
    """Search the in-memory catalog and return ranked matches."""
    if not query or not query.strip():
        return []

    catalog = get_all()
    if filter_type == "project":
        catalog = [e for e in catalog if e.type == "project"]
    elif filter_type == "lab":
        catalog = [e for e in catalog if e.type == "lab"]
    elif filter_type == "personal_project":
        catalog = [e for e in catalog if e.type == "personal_project"]

    query_tokens = _tokenize(query)
    scored = [(entry, _score_entry(query, query_tokens, entry)) for entry in catalog]
    scored.sort(key=lambda x: x[1], reverse=True)
    # The site lights up every match: leave out the ones that barely share a word.
    floor = max(_MIN_SCORE, scored[0][1] * _MIN_SHARE) if scored else 0
    scored = [(e, s) for e, s in scored if s >= floor]
    scored = _prefer_work_over_lab(query, scored)

    return [
        ProjectMatch(id=e.id, type=e.type, title=e.title, score=s, slug=e.slug)
        for e, s in scored[:limit]
    ]


def get_project(project_id: str) -> Optional[KBEntry]:
    """Retrieve a catalog entry by ID."""
    return get_by_id(project_id)


def generate_learning_path(query: str, limit: int = 8) -> list[ProjectMatch]:
    """Build an interleaved lab → project learning path for a topic."""
    all_matches = search_projects(query, limit=20, filter_type="all")
    if not all_matches:
        return []

    labs = [m for m in all_matches if m.type == "lab"]
    projects = [m for m in all_matches if m.type == "project"]
    personal = [m for m in all_matches if m.type == "personal_project"]

    path: list[ProjectMatch] = []
    for lab, proj in zip(labs, projects):
        path.append(lab)
        path.append(proj)

    tail = min(len(labs), len(projects))
    path.extend(labs[tail:])
    path.extend(projects[tail:])
    path.extend(personal)

    return path[:limit]
