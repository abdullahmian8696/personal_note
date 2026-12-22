"""Smart suggestions in plain Python (no AI service needed).

- keywords():         the most important words of a note (TF-IDF)
- suggest():          category, tags, title and priority, each with a reason
- extract_tasks():    finds action items like "Complete the report" in a note

The user always decides: suggestions are only shown, never applied automatically.
"""
import math
import re
from collections import Counter

from .categories import CATEGORIES
from .markdown_render import to_plain

STOPWORDS = set("""
a about above after again against all also am an and any are as at be because been before being
below between both but by can could did do does doing done down during each else even ever every
few for from further get got had has have having he her here hers him his how however i if in into
is it its itself just let like make many may me might more most much must my myself need no nor not
now of off often on once one only or other our ours out over own per please really same she should
since so some still such than that the their theirs them then there these they thing things this
those though through to too under until up upon us use used using very via was we well were what
when where which while who whom why will with within without would yet you your yours also etc
today tomorrow week next new note notes basically actually literally
simply quite think thought lot lots
""".split())

CATEGORY_HINTS = {
    "study": {"exam", "exams", "lecture", "lectures", "assignment", "assignments", "course",
              "chapter", "quiz", "professor", "homework", "study", "studying", "university",
              "class", "semester", "midterm", "final", "thesis", "learn", "learning", "revise",
              "revision", "notes", "python", "flask", "algorithm", "theory", "definition"},
    "work": {"meeting", "meetings", "client", "clients", "sprint", "project", "report", "team",
             "manager", "deadline", "deploy", "release", "review", "invoice", "office",
             "colleague", "presentation", "roadmap", "standup", "interview", "internship",
             "budget", "stakeholder", "ticket"},
    "ideas": {"idea", "ideas", "maybe", "could", "concept", "brainstorm", "startup", "app",
              "feature", "imagine", "possible", "inspiration", "someday", "prototype", "design",
              "plan", "plans", "experiment"},
    "personal": {"grocery", "groceries", "family", "birthday", "buy", "gym", "home", "doctor",
                 "trip", "travel", "friend", "friends", "mom", "dad", "shopping", "recipe",
                 "bill", "bills", "rent", "health", "workout", "holiday", "gift", "pay"},
}

HIGH_WORDS = {"urgent", "asap", "immediately", "critical", "important", "deadline", "today",
              "tonight", "tomorrow", "overdue", "must", "exam", "final"}
LOW_WORDS = {"someday", "maybe", "eventually", "later", "idea", "optional", "whenever"}

ACTION_VERBS = set("""
add analyse analyze apply arrange ask attend backup book bring build buy call cancel change check
clean collect complete confirm contact create debug decide define deliver deploy design discuss
do download draft edit email finish fix follow get go implement improve install invite learn make
meet migrate move order organise organize pay pick plan practise practice prepare present print
publish push read record refactor register reply research reserve review revise rewrite run
schedule send set share sign solve start study submit summarise summarize take talk test text
train translate update upload visit watch write
""".split())

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WORD = re.compile(r"[^\W\d_][\w'-]*", re.UNICODE)


def words(text: str) -> list[str]:
    return [w.lower().strip("'-") for w in WORD.findall(text or "")]


def content_words(text: str) -> list[str]:
    return [w for w in words(text) if len(w) > 2 and w not in STOPWORDS]


def keywords(title: str, content: str, doc_freq: dict[str, int] | None = None,
             total_docs: int = 0, limit: int = 6) -> list[str]:
    """Most important words: frequent in this note (title counts 3x), rare in the others."""
    counts = Counter(content_words(to_plain(content)))
    for w in content_words(title):
        counts[w] += 3
    scores = {}
    for w, tf in counts.items():
        idf = math.log((total_docs + 1) / ((doc_freq or {}).get(w, 0) + 1)) + 1 if doc_freq else 1
        scores[w] = tf * idf
    return [w for w, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]


def suggest_category(text: str) -> tuple[str | None, list[str]]:
    found = set(words(text))
    best, best_hits = None, []
    for key, hints in CATEGORY_HINTS.items():
        hits = sorted(found & hints)
        if len(hits) > len(best_hits):
            best, best_hits = key, hits
    return best, best_hits


def suggest_title(content: str) -> str:
    for line in (content or "").splitlines():
        line = re.sub(r"^\s*(#+|[-*+]|\d+[.)]|>)\s*", "", line).strip()
        line = re.sub(r"[*_`~]", "", line)
        if line:
            sentence = re.split(r"(?<=[.!?])\s", line)[0].rstrip(".!?:;, ")
            if len(sentence.split()) < 2 or line.startswith("|"):     # "Goals", table rows
                continue
            if len(sentence) > 60:
                sentence = sentence[:60].rsplit(" ", 1)[0] + "…"
            return sentence[:1].upper() + sentence[1:]
    return ""


def suggest_priority(text: str) -> tuple[int, str]:
    found = set(words(text))
    if found & HIGH_WORDS:
        return 3, f"mentions “{sorted(found & HIGH_WORDS)[0]}”"
    if found & LOW_WORDS:
        return 1, f"mentions “{sorted(found & LOW_WORDS)[0]}”"
    return 2, "no urgency words found"


def suggest(title: str, content: str, existing_tags: list[str],
            doc_freq: dict[str, int] | None = None, total_docs: int = 0) -> dict:
    """All suggestions for the editor, each with a short reason."""
    text = f"{title}\n{to_plain(content)}"
    category, hits = suggest_category(text)
    present = set(words(text))
    tags = [t for t in existing_tags if t in present]
    for word in keywords(title, content, doc_freq, total_docs, limit=8):
        if len(tags) >= 5:
            break
        if word not in tags and word not in CATEGORIES:
            tags.append(word)
    priority, why = suggest_priority(text)
    return {
        "category": category,
        "category_reason": f"words like {', '.join(hits[:3])}" if hits else "",
        "tags": tags[:5],
        "title": suggest_title(content) if content.strip() else "",
        "priority": priority,
        "priority_reason": why,
        "keywords": keywords(title, content, doc_freq, total_docs),
    }


# ---------- note -> tasks ----------

def _clean(part: str) -> str:
    part = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", part)              # [text](url) -> text
    part = re.sub(r"(\*\*|__|\*|`|~~)", "", part)                      # bold, italic, code
    part = re.sub(r"^\s*(?:[-*+]\s*)?(?:\[[ xX]\]\s*)?(?:\d+[.)]\s*)?", "", part)
    part = re.sub(r"^(?:\w+\s?){1,2}:\s+", "", part)        # "Urgent: email..." -> "email..."
    part = re.sub(r"^(?:today|tonight|tomorrow|next week|this week|later)\s*,?\s+", "",
                  part.strip(), flags=re.I)
    part = re.sub(r"^(?:and|then|also|to)\s+", "", part.strip(), flags=re.I)
    part = re.sub(r"^(?:i|we)\s+(?:need|have|must|should)(?:\s+to)?\s+", "", part, flags=re.I)
    part = re.sub(r"^(?:need|have|must|should)(?:\s+to)?\s+", "", part, flags=re.I)
    part = part.strip(" .;:!,")
    return part[:1].upper() + part[1:]


def _due_hint(text: str) -> str | None:
    low = text.lower()
    for hint in ["today", "tonight", "tomorrow", "next week"]:
        if hint in low:
            return "today" if hint == "tonight" else hint
    for day in WEEKDAYS:
        if re.search(rf"\b(by|on|before|this)\s+{day}\b", low):
            return day
    return None


def _starts_with_action(text: str) -> bool:
    first = words(_clean(text))[:1]
    return bool(first) and first[0] in ACTION_VERBS


def extract_tasks(content: str, limit: int = 20) -> list[dict]:
    """Find action items. Returns [{'text', 'priority', 'due_hint'}].

    - checklist / bullet / numbered lines ("- [ ] buy milk", "1. call Ali")
    - sentences that start with an action verb ("Prepare the slides.")
    - lists inside a sentence: "Complete X, prepare Y, and submit Z."
    """
    found: list[dict] = []

    def add(raw: str) -> None:
        text = _clean(raw)
        if 2 < len(text) <= 200 and text.lower() not in {t["text"].lower() for t in found}:
            priority, _ = suggest_priority(raw)
            found.append({"text": text, "priority": 3 if priority == 3 else 0,
                          "due_hint": _due_hint(raw)})

    for line in (content or "").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if re.match(r"^[-*+]\s*\[[xX]\]", stripped):        # already done: skip
            continue
        is_item = bool(re.match(r"^([-*+]|\d+[.)])\s+", stripped))
        for sentence in re.split(r"(?<=[.!?])\s+", stripped):
            parts = [p for p in re.split(r",\s*(?:and\s+)?|\s+and\s+|;\s*", sentence) if p.strip()]
            actions = [p for p in parts if _starts_with_action(p)]
            if len(actions) >= 2:
                for part in actions:
                    add(part)
            elif is_item or _starts_with_action(sentence) or re.search(
                    r"\b(need to|have to|must|todo|to do)\b", sentence, re.I):
                add(sentence)
    return found[:limit]
