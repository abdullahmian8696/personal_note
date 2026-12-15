"""The fixed list of note categories (key stored in the database -> label shown)."""

CATEGORIES: dict[str, str] = {
    "personal": "Personal",
    "study": "Study",
    "work": "Work",
    "ideas": "Ideas",
}
DEFAULT_CATEGORY = "personal"
