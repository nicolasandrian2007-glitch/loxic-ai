"""Find the headings of a document, also when its author typed them by hand.

Students often type "BAB II" or "2.1 Dasar Teori" as ordinary bold text, and PDFs store no
headings at all. So besides Word's heading styles this looks at how a line is written.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

LONGEST = 16  # Words in a heading.
DESCRIPTION = 80  # Words a "Sistematika Penulisan" spends on one chapter, at most.

_CHAPTER = re.compile(r"(?i:bab)\s+([IVXivx]+|\d+)\b\s*[.:–-]?\s*(.*)")
_NUMBERED = re.compile(r"(\d+(?:\.\d+)+)\.?\s+(.+)")
_LETTERED = re.compile(r"(?:[A-Z]|[IVX]+|\d+)\.\s+(.+)")
_PREFIX = re.compile(r"^(?:bab\s+(?:[ivx]+|\d+)\b|[ivx]+\.\d+(?:\.\d+)*\.?|(?:[ivx]+|[a-z]|\d+)\.(?!\d)|\d+(?:\.\d+)+\.?|\d+(?=\s))[\s.:–-]*", re.I)
# "Latar Belakang ........ 3", as in a table of contents.
_CONTENTS_LINE = re.compile(r"(?:\.{3,}|…|(?:\. ){3,}|\t)[\s.…]*(?:\d+|[ivxlc]+)?$")
# "Bab ini membahas teori ...", which describes a chapter instead of being one.
_DESCRIBES = re.compile(r"\bbab\s+(?:ini|[ivx]+|\d+)\b|^\W*(?:berisi|memuat|membahas|menjelaskan|menguraikan)\b", re.I)
_ENDS_IN_NUMBER = re.compile(r"\s(?:\d+|[ivxlc]+)$")


@dataclass
class Heading:
    title: str
    level: int
    start: int  # Where the viewer opens: a page for PDF, a paragraph for DOCX.
    page: int | None = None
    words: int = 0  # Words between this heading and the next one.


@dataclass
class _Line:
    text: str
    start: int
    page: int | None
    style: int | None = None  # Level of its Word heading style.
    prose: bool = True  # False for lines that can never be a heading.


def strip_number(title: str) -> str:
    """"BAB II Tinjauan Pustaka" and "2.1. Tinjauan Pustaka" become "Tinjauan Pustaka"."""
    title = " ".join(title.split())
    return _PREFIX.sub("", title).strip(" .:") or title


def normalise(title: str) -> str:
    """How titles are compared: without numbers, capitals, brackets and punctuation."""
    title = re.sub(r"\([^)]*\)", " ", strip_number(title)).casefold().replace("&", " dan ")
    return " ".join(re.findall(r"\w+", title))


def _lines(part: dict) -> Iterable[_Line]:
    for index, block in enumerate(part["blocks"]):
        if block.get("guide"):
            continue  # Guidance that LOXIC.AI itself put in an exported template.
        if block["type"] == "page":
            for text in block["text"].split("\n"):
                if text.strip():
                    yield _Line(text.strip(), block["page"] - 1, block["page"])
        elif block["type"] == "table":
            text = " ".join(cell for row in block["rows"] for cell in row)
            yield _Line(text, index, None, prose=False)
        elif block["type"] == "heading":
            yield _Line(" ".join(block["text"].split()), index, None, block["level"])
        else:
            yield _Line(block["text"], index, None, prose=not block.get("contents"))


def _in_contents(lines: list[_Line]) -> set[int]:
    """Lines that belong to a table of contents rather than to the text itself."""
    found = {n for n, line in enumerate(lines) if line.style is None and _CONTENTS_LINE.search(line.text)}
    pages: dict[int, list[int]] = {}
    for number, line in enumerate(lines):
        if line.page is not None and _ENDS_IN_NUMBER.search(line.text):
            if _CHAPTER.match(line.text) or _NUMBERED.match(line.text):
                pages.setdefault(line.page, []).append(number)
    for numbers in pages.values():
        if len(numbers) >= 4:  # One heading may end in a number, a page full of them may not.
            found.update(numbers)
    return found


def _is_title(text: str) -> bool:
    letters = text.lstrip("\"'“(")
    return bool(letters) and letters[0].isupper() and len(text.split()) <= LONGEST and text[-1] not in ",;:"


def read_outline(part: dict, known: dict[str, int]) -> list[Heading]:
    """The headings of one document, in order. `known` maps normalised titles that count
    as a heading even without a number, such as "daftar pustaka", to their usual level."""
    lines = list(_lines(part))
    contents = _in_contents(lines)
    styled = sum(line.style is not None for line in lines) >= 3
    found: list[tuple[int, Heading]] = []
    skip = -1
    for number, line in enumerate(lines):
        if number <= skip or not line.prose or number in contents:
            continue
        text = " ".join(line.text.split())
        heading, last = _heading(lines, number, text, line, known, styled, contents)
        if heading:
            skip = last
            found.append((last, heading))

    found = _without_descriptions(found, lines)
    # Headings such as "A. Latar Belakang" are chapters only if nothing is called "BAB".
    chapters = any(heading.level == 1 for _, heading in found)
    for _, heading in found:
        if heading.level == 0:
            heading.level = 2 if chapters else 1
    found = _without_repeats(found, lines)
    for (last, heading), (after, _) in zip(found, [*found[1:], (len(lines), None)]):
        heading.words = _count(lines, last, after)
    return [heading for _, heading in found]


def _heading(lines, number, text, line, known, styled, contents) -> tuple[Heading | None, int]:
    def make(title: str, level: int, last: int = number) -> tuple[Heading, int]:
        return Heading(title, level, line.start, line.page), last

    if chapter := _CHAPTER.fullmatch(text):
        rest = chapter[2]
        if _DESCRIBES.search(rest):
            return None, number
        if rest and _is_title(rest) and not rest.endswith("."):
            return make(rest, 1)
        if not rest and number + 1 < len(lines):  # The title stands on the next line.
            title = " ".join(lines[number + 1].text.split())
            if lines[number + 1].prose and number + 1 not in contents and _is_title(title) and not title.endswith("."):
                return make(strip_number(title), 1, number + 1)
        if not rest or line.style:
            return make(text, 1)
        return None, number
    if line.style is not None:
        return make(strip_number(text), min(line.style, 9))
    plain = normalise(text)
    if not styled and (match := _NUMBERED.fullmatch(text)):
        depth = match[1].count(".") + 1
        if depth <= 4 and _is_title(match[2]) and not match[2].endswith("."):
            return make(match[2], depth)
    if plain in known and _is_title(text) and not text.endswith("."):
        return make(strip_number(text), known[plain] if text == strip_number(text) else 0)
    if not styled and (match := _LETTERED.fullmatch(text)) and not _CHAPTER.match(match[1]):
        if match[1].isupper() and len(match[1]) > 5 and _is_title(match[1]) and not match[1].endswith("."):
            return make(match[1], 0)
    return None, number


def _without_descriptions(found: list[tuple[int, Heading]], lines: list[_Line]) -> list[tuple[int, Heading]]:
    """The section "Sistematika Penulisan" names every chapter and says what it is about.
    Those are not the chapters: counting them would hide that a chapter is missing."""
    kept: list[tuple[int, Heading]] = []
    inside = False
    listing = False  # Such a list starts again at the first chapter.
    for position, (last, heading) in enumerate(found):
        if normalise(heading.title).startswith("sistematika"):
            inside, listing = True, False
        elif inside:
            after = found[position + 1] if position + 1 < len(found) else None
            end = after[0] if after else len(lines)
            start = " ".join(" ".join(line.text for line in lines[last + 1 : min(end, last + 4)]).split()[:12])
            alone = after is None or after[1].level <= 1
            name = normalise(heading.title)
            listing = listing or any(earlier.level == 1 and normalise(earlier.title) == name for _, earlier in kept)
            short = 0 < _count(lines, last, end) <= DESCRIPTION
            if heading.level <= 1 and alone and short and (listing or _DESCRIBES.search(start)):
                continue
            inside = False
        kept.append((last, heading))
    return kept


def _count(lines: list[_Line], after: int, before: int) -> int:
    return sum(len(line.text.split()) for line in lines[after + 1 : before])


def _without_repeats(found: list[tuple[int, Heading]], lines: list[_Line]) -> list[tuple[int, Heading]]:
    """A title can appear again in a table of contents or at the top of every page. Keep the
    first one that is followed by real text."""
    ends = [number for number, _ in found[1:]] + [len(lines)]
    kept: dict[tuple[str, int], int] = {}
    for position, (last, heading) in enumerate(found):
        key = normalise(heading.title), heading.level
        filled = _count(lines, last, ends[position]) >= 8
        if key not in kept:
            kept[key] = position
        elif filled and heading.level == 1:
            first = kept[key]
            if _count(lines, found[first][0], ends[first]) < 8 and not _has_children(found, first, position):
                kept[key] = position
    chapters_only = set(kept.values())
    return [
        item
        for position, item in enumerate(found)
        # Subsections may share a title across chapters, such as "Definisi".
        if position in chapters_only or item[1].level > 1
    ]


def _has_children(found: list[tuple[int, Heading]], first: int, until: int) -> bool:
    return first + 1 < until and found[first + 1][1].level > found[first][1].level
