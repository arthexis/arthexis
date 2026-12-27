"""Read alternate copy once on the server. Never serialize the left operand."""
from apps.configuration.codec import ConfigurationError

from .advances import BODY, TITLE


def _width(fragment, headline):
    metrics = TITLE if headline else BODY
    tracking = 12 if headline else 0
    return sum(metrics.get(ch, 1000) - tracking for ch in fragment) / 1000


def segments(text, *, headline=False):
    """Return visible text and optional minimum width in em, preserving spaces."""
    parts = []
    buffer = []
    inside = False
    width = None
    i = 0

    def flush():
        if buffer:
            parts.append({"text": "".join(buffer)})
            buffer.clear()

    def invalid():
        raise ConfigurationError("Invalid alternate copy markup.")

    while i < len(text):
        if text[i] == chr(92) and i + 1 < len(text) and text[i+1] in "[]|\\":
            buffer.append(text[i+1])
            i += 2
        elif text.startswith("[[", i):
            if inside:
                invalid()
            flush()
            inside = True
            i += 2
        elif text.startswith("]]", i):
            if not inside or width is None or not "".join(buffer).strip():
                invalid()
            parts.append({"text": "".join(buffer), "em": width})
            buffer.clear()
            inside = False
            width = None
            i += 2
        elif inside and text[i] == "|":
            if width is not None or not buffer:
                invalid()
            width = _width(buffer, headline)
            buffer.clear()
            i += 1
        else:
            buffer.append(text[i])
            i += 1
    if inside:
        invalid()
    flush()
    return parts
