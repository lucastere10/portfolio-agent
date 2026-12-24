"""Build compact knowledge context blocks for the conversational agent."""

from __future__ import annotations

from src.domain.models import KBEntry, ProjectMatch
from src.knowledge_base.loader import get_by_id


_LABELS = {
    "pt": {
        "project": "Case",
        "personal_project": "Produto próprio",
        "lab": "Lab",
        "summary": "Resumo",
        "tagline": "Em uma frase",
        "technologies": "Tecnologias",
        "context": "Problema",
        "challenges": "O que era difícil",
        "highlights": "Pontos principais",
        "decisions": "Decisões",
        "tradeoffs": "Trade-offs",
        "implementation": "Como foi construído",
        "key_point": "Peça central",
        "flow": "Caminho passo a passo",
        "narrative": "O que o lab mostra",
        "learnings": "O que aprendi",
        "demonstrates": "O que faz",
        "page": "página",
        "demo": "produto no ar",
        "code": "código",
        "repo": "código da API",
    },
    "en": {
        "project": "Case study",
        "personal_project": "Own product",
        "lab": "Lab",
        "summary": "Summary",
        "tagline": "In one sentence",
        "technologies": "Technologies",
        "context": "Problem",
        "challenges": "What was hard",
        "highlights": "Highlights",
        "decisions": "Decisions",
        "tradeoffs": "Trade-offs",
        "implementation": "How it was built",
        "key_point": "Key piece",
        "flow": "Step by step",
        "narrative": "What the lab shows",
        "learnings": "What I learned",
        "demonstrates": "What it does",
        "page": "page",
        "demo": "live product",
        "code": "code",
        "repo": "API code",
    },
}


def _labels(lang: str) -> dict[str, str]:
    return _LABELS["pt" if lang == "pt" else "en"]


def site_path(path: str, lang: str) -> str:
    """Path of a page in the reply language: English pages live under /en."""
    path = path if path.startswith("/") else f"/{path}"
    return path if lang == "pt" else f"/en{path}"


def _clip(text: str, limit: int) -> str:
    """Whole sentences up to the limit; a hard cut only when the first is longer."""
    text = text.strip()
    if len(text) <= limit:
        return text
    end = max(text.rfind(mark, 0, limit) for mark in (". ", "? ", "! "))
    if end > 0:
        return text[: end + 1]
    return text[: limit - 3].rstrip() + "..."


def _entry_links_line(entry: KBEntry, lang: str) -> str:
    label = _labels(lang)
    parts = [f"[{label['page']}]({site_path(entry.slug, lang)})"]
    if entry.demo_url:
        parts.append(f"[{label['demo']}]({entry.demo_url})")
    if entry.github_url:
        parts.append(f"[{label['code']}]({entry.github_url})")
    if entry.repo_url:
        parts.append(f"[{label['repo']}]({entry.repo_url})")
    return "Links: " + " · ".join(parts)


def format_entry_details(entry: KBEntry, lang: str, *, compact: bool = False) -> str:
    """Context for a catalog entry, in the site's own words for the language."""
    label = _labels(lang)

    def text(field: str):
        return entry.localized(field, lang)

    summary = _clip(text("summary"), 160 if compact else 420)
    lines = [
        f"[{label[entry.type]}] {text('title')} (id: {entry.id})",
        f"{label['summary']}: {summary}",
    ]
    if entry.technologies:
        # The main entry lists all of them: a missing one reads as "not used".
        shown = entry.technologies[:8] if compact else entry.technologies
        lines.append(f"{label['technologies']}: {', '.join(shown)}")
    lines.append(_entry_links_line(entry, lang))

    def bullets(name: str, items: list[str], limit: int) -> None:
        if items:
            lines.append(f"{label[name]}:")
            lines.extend(f"  - {item}" for item in items[:limit])

    if compact:
        bullets("learnings", text("learnings"), 1)
        return "\n".join(lines)

    if text("tagline") and text("tagline") != text("summary"):
        lines.append(f"{label['tagline']}: {text('tagline')}")
    if text("context") and text("context") != text("summary"):
        lines.append(f"{label['context']}: {_clip(text('context'), 280)}")
    if text("key_point"):
        lines.append(f"{label['key_point']}: {text('key_point')}")
    bullets("flow", text("flow"), 5)
    # Own products keep their highlights in this field, not difficulties.
    is_product = entry.type == "personal_project"
    bullets("highlights" if is_product else "challenges", text("challenges"), 4)
    bullets(
        "decisions",
        [f"{d.title}: {_clip(d.reasoning, 220)}" for d in text("decisions")],
        3,
    )
    if text("tradeoffs"):
        lines.append(f"{label['tradeoffs']}: {_clip(text('tradeoffs'), 260)}")
    if text("implementation"):
        lines.append(f"{label['implementation']}: {_clip(text('implementation'), 640)}")
    bullets("narrative", text("narrative"), 4)
    bullets("learnings", text("learnings"), 3)
    if entry.type != "project":
        bullets("demonstrates", text("demonstrates"), 5)

    return "\n".join(lines)


def format_overview_line(entry: KBEntry, lang: str) -> str:
    """One-liner for portfolio browse context."""
    line = _clip(entry.localized("tagline", lang) or entry.localized("summary", lang), 120)
    return (
        f"- [{_labels(lang)[entry.type]}] {entry.localized('title', lang)} "
        f"({site_path(entry.slug, lang)}): {line}"
    )


def no_match_context(lang: str) -> str:
    """Nothing on the site covers the question: the honest answer is short."""
    if lang == "pt":
        return (
            "Nenhum item do site trata disso. Diga isso em uma frase, sem apontar um "
            "case como se cobrisse o assunto, e ofereça a página de contato."
        )
    return (
        "No item on the site covers this. Say so in one sentence, without pointing to "
        "a case as if it did, and offer the contact page."
    )


def build_matches_context(
    matches: list[ProjectMatch],
    lang: str,
    primary_id: str | None,
) -> str:
    """Primary + at most one related entry."""
    if not matches:
        return no_match_context(lang)

    ordered: list[ProjectMatch] = []
    if primary_id:
        for m in matches:
            if m.id == primary_id:
                ordered.append(m)
                break
    for m in matches:
        if primary_id and m.id == primary_id:
            continue
        ordered.append(m)
        if len(ordered) >= 2:
            break
    if not ordered:
        ordered = matches[:2]

    sections: list[str] = []
    for match in ordered:
        entry = get_by_id(match.id)
        if entry is None:
            continue
        is_primary = match.id == primary_id
        if lang == "pt":
            marker = (
                "★ PRINCIPAL (estação acesa no mapa do site)"
                if is_primary
                else "- Relacionado"
            )
        else:
            marker = (
                "★ PRIMARY (station lit on the site map)"
                if is_primary
                else "- Related"
            )
        details = format_entry_details(entry, lang, compact=not is_primary)
        sections.append(f"{marker}\n{details}")

    return "\n\n".join(sections)


def build_overview_context(
    matches: list[ProjectMatch],
    lang: str,
    primary_id: str | None,
) -> str:
    """Browse intent: short answer guidance + compact name list (not full essays)."""
    _ = primary_id
    if lang == "pt":
        header = (
            "MODO OVERVIEW: no máximo 80 palavras no total. "
            "Formato: uma frase de enquadramento, depois até 4 itens da lista, "
            "um por linha, com o nome em negrito e meia frase. "
            "Se a pergunta tiver um filtro (por exemplo, IA), cite só o que atende ao filtro. "
            "Convide a aprofundar um item. "
            "NÃO diga que nenhum projeto foi encontrado se a lista abaixo não estiver vazia."
        )
    else:
        header = (
            "OVERVIEW MODE: at most 80 words in total. "
            "Format: one framing sentence, then up to 4 items from the list, "
            "one per line, name in bold and half a sentence. "
            "If the question has a filter (for example, AI), name only what matches it. "
            "Invite them to go deeper on one item. "
            "Do NOT say that no projects were found if the list below is non-empty."
        )

    lines: list[str] = []
    for match in matches[:6]:
        entry = get_by_id(match.id)
        if entry is None:
            continue
        lines.append(format_overview_line(entry, lang))

    body = "\n".join(lines) if lines else (
        "Nenhum item." if lang == "pt" else "No items."
    )
    label = "Destaques disponíveis:" if lang == "pt" else "Available highlights:"
    return f"{header}\n\n{label}\n{body}"


def build_hire_context(matches: list[ProjectMatch], lang: str) -> str:
    """For "why should I hire you": the promise of the site, and its proof."""
    from src.knowledge_base.loader import get_profile

    promise = get_profile().get(f"headline_{'pt' if lang == 'pt' else 'en'}", "")
    if lang == "pt":
        header = (
            f"A PESSOA QUER SABER POR QUE CONFIAR NO LUCAS. A resposta do site é: {promise} "
            "Comece por ela, em uma frase. Depois prove com um fato concreto de cada case "
            "abaixo, com o link, e termine com a página de contato. No máximo 80 palavras. "
            "NÃO diga que falta informação, NÃO se elogie e NÃO se compare com outras pessoas."
        )
    else:
        header = (
            f"THE VISITOR WANTS TO KNOW WHY TO TRUST LUCAS. The site's answer is: {promise} "
            "Open with it, in one sentence. Then prove it with one concrete fact from each "
            "case below, with its link, and close with the contact page. At most 80 words. "
            "Do NOT say that information is missing, do NOT praise yourself and do NOT "
            "compare yourself with other people."
        )
    entries = [entry for m in matches if (entry := get_by_id(m.id)) is not None]
    details = [format_entry_details(entry, lang) for entry in entries]
    return "\n\n".join([header, *details])


def build_profile_context(lang: str) -> str:
    """Short profile context for the system instruction (lang-aware)."""
    from src.knowledge_base.loader import get_persona, get_profile, get_skills

    profile = get_profile()
    persona = get_persona()
    skills = get_skills()

    lang = "pt" if lang == "pt" else "en"

    def persona_list(key: str) -> str:
        return "\n".join(f"- {item}" for item in persona.get(f"{key}_{lang}", []))

    specialties = "\n".join(f"- {s}" for s in profile.get(f"specialties_{lang}", []))
    techs = ", ".join(skills.get("technologies", [])[:15])
    links = profile.get("links") or {}

    return f"""Name: {profile.get("name", "Lucas Caldas")}
Role: {profile.get(f"role_{lang}", "")}
What the site opens with: {profile.get(f"headline_{lang}", "")}
About: {profile.get(f"about_{lang}", "")}
Current focus: {persona.get(f"current_focus_{lang}", "")}
Availability: {profile.get(f"availability_{lang}", "")}
Technologies: {techs}

Specialties:
{specialties}

Highlights of my work:
{persona_list("career_highlights")}

What to recommend, and to whom:
{persona_list("preferred_projects")}

Voice: {persona.get(f"voice_{lang}", "")}

Conversation:
{persona_list("conversation_hooks")}

Boundaries:
{persona_list("boundaries")}

Links:
- LinkedIn: {links.get("linkedin", "")}
- GitHub: {links.get("github", "")}
- Contact page: {site_path("/contact", lang)}"""
