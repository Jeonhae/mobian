import unicodedata


def normalize_word_key(word: str) -> str:
    """Return the lookup key for a complete word.

    Multi-character mode joins the selected characters without separators, so
    source words that contain punctuation or whitespace (for example
    ``一不做，二不休``) must be normalized before they can match. Only Unicode
    punctuation and whitespace are removed; Han, Latin, digits and other
    symbols are preserved.
    """
    return "".join(
        char
        for char in word
        if not char.isspace() and not unicodedata.category(char).startswith("P")
    )
