"""The documentation points to places and options that exist."""

from __future__ import annotations

from functools import cache
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).parent.parent
PACKAGE = ROOT / "custom_components" / "checkbaby"
SKIPPED = {"node_modules", "target", "site-packages"}
GITHUB = re.compile(r"https://github\.com/Puma7/HACheckBaby/(?:blob|tree)/main/(.*)")

# Options that the documentation quotes by name, and the pages in docs/en and
# docs/de that do so.
QUOTED_OPTIONS = {
    "push_image": ("how-it-works", "safety-and-privacy", "troubleshooting"),
    "critical_tts_services": ("how-it-works", "troubleshooting"),
    "push_clip": ("safety-and-privacy",),
    "internet_entity": ("installation",),
}


def _markdown() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("*.md")
        if not any(part in SKIPPED or part.startswith(".") for part in path.relative_to(ROOT).parts[:-1])
    )


def _without_code(text: str) -> str:
    return re.sub(r"^[ \t]*```.*?^[ \t]*```", "", text, flags=re.MULTILINE | re.DOTALL)


@cache
def _anchors(path: Path) -> frozenset[str]:
    """The anchors GitHub gives the headings of a page."""
    text = _without_code(path.read_text(encoding="utf-8"))
    anchors = set(re.findall(r'(?:id|name)="([^"]+)"', text))
    seen: dict[str, int] = {}
    for heading in re.findall(r"^#{1,6}\s+(.*)$", text, flags=re.MULTILINE):
        plain = re.sub(r"<[^>]+>", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading))
        kept = "".join(char for char in plain.strip().lower() if char.isalnum() or char in " -_")
        anchor = kept.replace(" ", "-")
        count = seen.get(anchor, 0)
        seen[anchor] = count + 1
        anchors.add(f"{anchor}-{count}" if count else anchor)
    return frozenset(anchors)


def _broken(page: Path) -> list[str]:
    text = _without_code(page.read_text(encoding="utf-8"))
    links: list[str] = re.findall(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", text)
    links += re.findall(r'(?:src|href|srcset)="([^"]+)"', text)
    broken: list[str] = []
    for link in links:
        base, target = page.parent, link
        if own := GITHUB.fullmatch(link):
            base, target = ROOT, own[1]
        elif re.match(r"[a-z][a-z+.-]*:", link):
            continue
        name, _, anchor = target.partition("#")
        file = (base / unquote(name)).resolve() if name else page
        if not file.exists() or (anchor and file.suffix == ".md" and unquote(anchor) not in _anchors(file)):
            broken.append(link)
    return broken


@pytest.mark.parametrize("page", _markdown(), ids=lambda page: page.relative_to(ROOT).as_posix())
def test_links_lead_somewhere(page: Path) -> None:
    assert _broken(page) == []


def _option_labels(node: Any, key: str) -> set[str]:
    """Every label the option dialogs show for this field."""
    if not isinstance(node, dict):
        return set()
    labels = {node["data"][key]} if isinstance(node.get("data"), dict) and key in node["data"] else set[str]()
    return labels.union(*(_option_labels(child, key) for child in node.values()))


@pytest.mark.parametrize(("language", "strings"), [("en", "strings.json"), ("de", "translations/de.json")])
@pytest.mark.parametrize("option", QUOTED_OPTIONS)
def test_quoted_options_carry_their_real_name(language: str, strings: str, option: str) -> None:
    labels = _option_labels(json.loads((PACKAGE / strings).read_text(encoding="utf-8"))["options"], option)
    assert len(labels) == 1, f"{option} has no single label in {strings}"
    label = labels.pop()
    for name in QUOTED_OPTIONS[option]:
        page = ROOT / "docs" / language / f"{name}.md"
        assert label in page.read_text(encoding="utf-8"), f"{page.name} does not call the option “{label}”"


@pytest.mark.parametrize("page", sorted((ROOT / "docs" / "en").glob("*.md")), ids=lambda page: page.name)
def test_both_languages_have_the_same_structure(page: Path) -> None:
    def outline(path: Path) -> list[int]:
        text = _without_code(path.read_text(encoding="utf-8"))
        return [len(marks) for marks in re.findall(r"^(#{1,6}) ", text, flags=re.MULTILINE)]

    assert outline(page) == outline(ROOT / "docs" / "de" / page.name)
