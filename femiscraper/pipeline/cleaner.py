import re
from html import unescape

from bs4 import BeautifulSoup

_RE_SPACES = re.compile(r"[ \t]+")
_RE_BLANK_LINES = re.compile(r"\n{3,}")


def clean_text(text: str) -> str:
    text = BeautifulSoup(text, "html.parser").get_text(separator=" ")
    text = unescape(text)
    text = _RE_SPACES.sub(" ", text)
    text = _RE_BLANK_LINES.sub("\n\n", text)
    return text.strip()
