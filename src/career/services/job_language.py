"""Canonical language detection for persisted job applications.

The decision must be stable across every consumer (intake, derived packs,
CV content and review). A small marker list is enough for most documents but
breaks when the LinkedIn chrome header ("Sobre a vaga") competes with a single
English marker, or when a domain term such as "supply chain" appears inside an
otherwise Portuguese description. We therefore:

1. strip the generated chrome and the LinkedIn appended-skills footer, which
   are interface text and not part of the vacancy;
2. score function words (articles, pronouns, prepositions, verbs) that are the
   strongest cross-domain signal of the prose language;
3. combine that with the curated domain markers and Portuguese accents.
"""

from __future__ import annotations

import re


_ENGLISH_MARKERS = (
    " about the role ",
    " about the job ",
    " job summary ",
    " job description ",
    " the role ",
    " responsibilities ",
    " requirements ",
    " qualifications ",
    " what you'll ",
    " you will ",
    " we're looking ",
    " cross-functional ",
    " stakeholders ",
    " business operations ",
    " supply chain ",
    " customer success ",
)

_PORTUGUESE_MARKERS = (
    " sobre a vaga ",
    " responsabilidades ",
    " requisitos ",
    " qualificações ",
    " qualificacoes ",
    " o que buscamos ",
    " buscamos ",
    " você ",
    " voce ",
    " atuação ",
    " atuacao ",
    " experiência ",
    " experiencia ",
)

# High-frequency function words are the most reliable cross-domain signal.
_ENGLISH_FUNCTION_WORDS = frozenset(
    """
    the a an and or but if then else of to in on at by for with from into over under
    is are was were be been being am do does did done have has had having will would
    shall should can could may might must this that these those it its they them
    their we our us you your yours he she his her him as not no nor so than too very
    just about across after before between during through while when where which who
    what how because also more most some such only own same other another each both
    few many any all there here ours we're you're they're i'm it's don't doesn't
    isn't aren't won't can't role responsibilities requirements qualifications
    experience skills work team teams manage management business operations customer
    data improve processes support build help lead make take get keep send review
    candidate candidates ability strong excellent proven preferred required plus
    bonus benefits
    """.split()
)

_PORTUGUESE_FUNCTION_WORDS = frozenset(
    """
    o a os as um uma uns umas de do da dos das em no na nos nas por para com sem sob
    sobre e ou mas se então pois que quem qual quais quando onde como porque também
    é são foi foram era eram ser estar sido sendo tem têm tinha tinham ter havia há
    pode podem podia poder deve devem dever vai vão ir este esta estes estas esse
    essa esses essas isso aquilo aquele aquela seu sua seus suas dele dela deles
    delas meu minha nosso nossa não sim já ainda mais menos muito pouco todo toda
    todos todas outro outra ao aos à às pelo pela pelos pelas num numa dum duma
    experiência requisitos responsabilidades qualificações conhecimentos habilidades
    atuação trabalho equipe times gestão processo processos cliente clientes dados
    melhorar negócios operações logística operacional cargo vaga empresa localização
    profissional anos meses conhecimento inglês espanhol
    """.split()
)

_PORTUGUESE_ACCENT_RE = re.compile(r"[ãõçáéíóúâêôà]")

_CHROME_LINE_RE = re.compile(
    r"^\s*(sobre a vaga|about the job|about us|job description|descri[çc][aã]o da vaga|"
    r"descri[çc][aã]o do cargo|o que buscamos|responsabilidades|responsibilities|requisitos|"
    r"requirements|qualifica[çc][õo]es|qualifications|job summary|the role|your role|"
    r"your responsibilities|what you'll do|what you will do|overview|"
    r"suas qualifica[çc][õo]es para esta vaga|"
    r"requisitos adicionados pelo anunciante da vaga)"
    r"\s*:?\s*$",
    re.IGNORECASE,
)

# LinkedIn appends an auto-generated block of extra required skills, often in
# the viewer's interface language, after the vacancy text.
_APPENDED_FOOTER_RE = re.compile(
    r"requisitos adicionados pelo anunciante da vaga", re.IGNORECASE
)

_TOKEN_RE = re.compile(r"[a-zà-ÿ']+")


def _description_body(text: str) -> str:
    normalized = text or ""
    match = re.search(
        r"^##\s*Descri[çc][aã]o da vaga\s*$", normalized, re.MULTILINE | re.IGNORECASE
    )
    if match:
        normalized = normalized[match.end():]
    footer = _APPENDED_FOOTER_RE.search(normalized)
    if footer:
        normalized = normalized[: footer.start()]
    lines = [line for line in normalized.splitlines() if not _CHROME_LINE_RE.match(line)]
    return "\n".join(lines)


def _language_scores(text: str) -> tuple[int, int]:
    body = _description_body(text)
    padded = " " + " ".join(body.casefold().split()) + " "
    english = sum(padded.count(marker) for marker in _ENGLISH_MARKERS)
    portuguese = sum(padded.count(marker) for marker in _PORTUGUESE_MARKERS)
    tokens = _TOKEN_RE.findall(padded)
    english += sum(1 for token in tokens if token in _ENGLISH_FUNCTION_WORDS)
    portuguese += sum(1 for token in tokens if token in _PORTUGUESE_FUNCTION_WORDS)
    # Portuguese accents are strong evidence of Portuguese prose and are absent
    # from English vacancies except for rare proper names.
    portuguese += len(_PORTUGUESE_ACCENT_RE.findall(body))
    return english, portuguese


def detect_job_language(text: str) -> str:
    """Return the CV language for a possibly mixed-language job document."""
    english_score, portuguese_score = _language_scores(text)
    return "en" if english_score > portuguese_score else "pt-BR"
