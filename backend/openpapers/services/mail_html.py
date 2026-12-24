"""The HTML of an e-mail, made safe before it leaves the API (plan section 14).

The browser cleans it again with DOMPurify and shows it in a sandbox without scripts; this is the
first of those layers, for every caller. nh3, the binding of the ammonia sanitiser
(https://nh3.readthedocs.io/en/latest/), does the parsing and the allow-lists.
"""

from __future__ import annotations

import html as html_entities
from importlib import import_module


def attribute(tag: str, name: str, value: str) -> str | None:
    """nh3's ``attribute_filter``: the value to keep, or None to drop the attribute.

    Pictures come from the message itself (the engine writes them as data URLs): one that would be
    fetched from elsewhere tells the sender that the mail was read. Nothing else carries ``data:``.
    """
    if name == "src":
        return value if tag == "img" and value.startswith("data:image/") else None
    if name in ("href", "cite") and value.strip().lower().startswith("data:"):
        return None
    return value


def clean(body: str) -> tuple[str, str]:
    """The safe HTML and its words. ImportError when the sanitiser is not installed."""
    # Imported here: without it this one route refuses, and everything else runs.
    nh3 = import_module("nh3")
    safe: str = nh3.clean(
        body, attribute_filter=attribute, url_schemes=nh3.ALLOWED_URL_SCHEMES | {"data"}
    )
    words: str = nh3.clean(body, tags=set())
    return safe, html_entities.unescape(words)
