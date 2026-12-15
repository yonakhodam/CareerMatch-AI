"""One conservative, idempotent text normalization implementation."""
import html
import math
import re
import unicodedata


def clean_text(value):
    """Return normalized text; null is empty text, never the literal 'nan'.

    NFKC preserves technical punctuation. Repeated HTML decoding reaches a
    fixed point so nested entities do not require downstream preprocessing.
    Original text must be retained by the caller.
    """
    if value is None or value.__class__.__name__ in {"NAType", "NaTType"}:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    text = str(value)
    while True:
        decoded = unicodedata.normalize("NFKC", html.unescape(text))
        if decoded == text:
            break
        text = decoded
    text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(" " if unicodedata.category(c) in {"Cc", "Cf"} and c != "\n" else c for c in text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n+", "\n", text).strip()
