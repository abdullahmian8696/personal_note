"""Built-in writing assistant (plain Python, works offline).

These are simple, explainable text techniques, not a language model:
- summary / key points: "extractive" summary, the sentences with the most
  important words (word frequency) are kept in their original order
- grammar: fixes common mistakes with rules (capital letters, "i" -> "I",
  doubled words, spaces before punctuation, a list of common misspellings)
- questions: turns definitions ("X is Y") into study questions ("What is X?")
If an AI service is configured, assistant.py uses it instead (better quality).
"""
import re
from collections import Counter

from .markdown_render import to_plain
from .smart import content_words, keywords, suggest_title

MISSPELLINGS = {
    "teh": "the", "recieve": "receive", "seperate": "separate", "definately": "definitely",
    "occured": "occurred", "untill": "until", "wich": "which", "becuase": "because",
    "alot": "a lot", "dont": "don't", "cant": "can't", "wont": "won't", "doesnt": "doesn't",
    "isnt": "isn't", "im": "I'm", "ive": "I've", "thier": "their", "goverment": "government",
    "enviroment": "environment", "occassion": "occasion", "tommorow": "tomorrow",
    "begining": "beginning", "beleive": "believe", "calender": "calendar", "existance": "existence",
}
PRONOUNS = {"i", "we", "you", "it", "this", "that", "they", "he", "she", "there", "here"}
FILLERS = r"\b(very|really|just|basically|actually|literally|quite|simply|kind of|sort of)\s+"


def sentences(text: str) -> list[str]:
    plain = "\n".join(re.sub(r"^\s*([-*+]|\d+[.)]|#+|>)?\s*(\[[ xX]\]\s*)?", "", line)
                      for line in to_plain_lines(text))
    parts = re.split(r"(?<=[.!?])\s+|\n+", plain)
    return [p.strip() for p in parts if len(p.strip()) > 2]


def to_plain_lines(text: str) -> list[str]:
    """Plain text lines, without tables, rules and code fences (they aren't sentences)."""
    lines = []
    for line in (text or "").splitlines():
        bare = line.strip()
        if not bare or bare.startswith(("|", "#", "```")) or re.fullmatch(r"[-*_=\s]{3,}", bare):
            continue
        lines.append(to_plain(line))
    return lines


def rank_sentences(text: str) -> list[tuple[int, str, float]]:
    sents = sentences(text)
    freq = Counter(content_words(" ".join(sents)))
    ranked = []
    for i, s in enumerate(sents):
        ws = content_words(s)
        score = sum(freq[w] for w in ws) / (len(ws) ** 0.5) if ws else 0
        ranked.append((i, s, score))
    return ranked


def summarize(text: str, count: int = 3) -> str:
    best = sorted(rank_sentences(text), key=lambda r: -r[2])[:count]
    return fix_grammar(" ".join(s if s[-1] in ".!?" else s + "." for _, s, _ in sorted(best)))


def key_points(text: str, count: int = 5) -> str:
    best = sorted(rank_sentences(text), key=lambda r: -r[2])[:count]
    return "\n".join(f"- {fix_grammar(s.strip()).rstrip('.')}" for _, s, _ in sorted(best))


def fix_grammar(text: str) -> str:
    def fix_word(m: re.Match) -> str:
        word = m.group(0)
        fixed = MISSPELLINGS.get(word.lower())
        if not fixed:
            return word
        return fixed[0].upper() + fixed[1:] if word[0].isupper() else fixed

    out = re.sub(r"\b[A-Za-z]+\b", fix_word, text)
    out = re.sub(r"\b(\w+)\s+\1\b", r"\1", out, flags=re.I)          # "the the" -> "the"
    out = re.sub(r"\bi\b", "I", out)                                 # "i think" -> "I think"
    out = re.sub(r"[ \t]+([,.!?;:])", r"\1", out)                    # "word ," -> "word,"
    out = re.sub(r"([,.!?;:])(?=[A-Za-z])", r"\1 ", out)             # "a,b" -> "a, b"
    out = re.sub(r"[ \t]{2,}", " ", out)                             # double spaces
    out = re.sub(r"(^|[.!?]\s+|\n\s*(?:[-*+]\s+)?)([a-z])",          # capital letter at start
                 lambda m: m.group(1) + m.group(2).upper(), out)
    lines = []
    for line in out.splitlines():
        stripped = line.rstrip()
        is_prose = stripped and not re.match(r"^\s*([-*+#>|]|\d+[.)]|```)", stripped)
        if is_prose and stripped[-1].isalnum() and len(stripped.split()) > 3:
            stripped += "."
        lines.append(stripped)
    return "\n".join(lines)


def improve(text: str) -> str:
    return fix_grammar(re.sub(FILLERS, "", text, flags=re.I))


def bullets(text: str) -> str:
    return "\n".join(f"- {fix_grammar(s.strip()).rstrip('.').strip()}" for s in sentences(text))


def questions(text: str, title: str = "") -> str:
    qs: list[str] = []
    for s in sentences(text):
        m = re.match(r"^((?:the\s+|a\s+|an\s+)?[\w' -]{2,50}?)\s+(is|are|means|refers to)\s+",
                     s, re.I)
        subject = m.group(1).strip() if m else ""
        first = subject.split()[0].lower() if subject else ""
        if m and first not in PRONOUNS and len(subject.split()) <= 5:
            verb = "are" if m.group(2).lower() == "are" else "is"
            if first in ("the", "a", "an"):
                subject = subject[0].lower() + subject[1:]
            qs.append(f"What {verb} {subject}?")
            continue
        m = re.match(r"^((?:the\s+|a\s+|an\s+)?[A-Za-z][\w-]*(?:\s+[\w-]+){0,2}?)\s+"
                     r"(make|cause|store|combine|return|create|allow|help|use|contain|protect|"
                     r"improve|reduce|increase|convert|connect|control)(s?)\b", s, re.I)
        first = m.group(1).split()[0].lower() if m else ""
        if m and first not in PRONOUNS:
            subject = m.group(1)
            if first in ("the", "a", "an"):
                subject = subject[0].lower() + subject[1:]
            qs.append(f"What {'does' if m.group(3) else 'do'} {subject} do?")
    for word in keywords(title, text, limit=4):
        if len(qs) >= 6:
            break
        q = f"Explain “{word}” in your own words."
        if q not in qs:
            qs.append(q)
    return "\n".join(f"{i}. {q}" for i, q in enumerate(qs[:6], 1))


def titles(text: str, title: str = "") -> str:
    ideas = []
    first = suggest_title(text)
    if first:
        ideas.append(first)
    kws = keywords(title, text, limit=3)
    if kws:
        ideas.append(" & ".join(k.capitalize() for k in kws[:2]))
        ideas.append(f"Notes on {kws[0]}")
        ideas.append(f"{kws[0].capitalize()}: key ideas")
    return "\n".join(f"- {t}" for t in dict.fromkeys(ideas))


def structure(text: str, title: str = "") -> str:
    head = title or suggest_title(text) or "Notes"
    return (f"# {head}\n\n## Summary\n{summarize(text, 2)}\n\n"
            f"## Key points\n{key_points(text, 5)}\n\n## Details\n{text.strip()}\n")


def expand(text: str, title: str = "") -> str:
    kws = keywords(title, text, limit=3)
    topic = kws[0] if kws else "this topic"
    return (f"{text.strip()}\n\n## Background\n_Why does {topic} matter? Add context here._\n\n"
            f"## Example\n_Give a concrete example of {topic}._\n\n"
            f"## Next steps\n- _What will you do with this?_")


def explain(text: str, title: str = "") -> str:
    kws = keywords(title, text, limit=4)
    lines = ["Key terms in this note and where they appear:"]
    for word in kws:
        context = next((s for s in sentences(text) if word in s.lower()), "")
        lines.append(f"- **{word}**: {context}")
    lines.append("\n_For full explanations, connect an AI service (see README)._")
    return "\n".join(lines)


ACTIONS = {
    "summarize": lambda t, title: summarize(t),
    "key_points": lambda t, title: key_points(t),
    "grammar": lambda t, title: fix_grammar(t),
    "improve": lambda t, title: improve(t),
    "expand": expand,
    "bullets": lambda t, title: bullets(t),
    "questions": questions,
    "explain": explain,
    "titles": titles,
    "structure": structure,
}


def run(action: str, text: str, title: str = "") -> str:
    return ACTIONS[action](text, title)
