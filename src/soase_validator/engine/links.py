"""Markdown links to files for hover popups.

The module imports nothing from the Engine, so any Engine module can use it.
The link target is the only place a machine path appears in a popup.
"""

from __future__ import annotations

import re
from pathlib import Path

_MARKDOWN_SPECIALS = re.compile(r"([\\`*_\[\]<>&|~])")


def escape_markdown(text: str) -> str:
    """Escape the characters that Markdown reads as syntax in link text.

    Args:
        text: Plain text.

    Returns:
        The text with a backslash before each special character.
    """
    return _MARKDOWN_SPECIALS.sub(r"\\\1", text)


def link(name: str, file: Path | None) -> str:
    """Build a Markdown link from a name to a file.

    Args:
        name: The text shown for the link.
        file: The file the link opens, or None when no file is known.

    Returns:
        ``[name](uri)`` with the URI of the file, or the escaped name alone
        when the file is None or not an absolute path.
    """
    text = escape_markdown(name)
    if file is None or not file.is_absolute():
        return text
    uri = file.as_uri().replace("(", "%28").replace(")", "%29")
    return f"[{text}]({uri})"
