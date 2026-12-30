"""Citations and reference lists, in the Indonesian use of APA 7 and in IEEE.

Code writes these from known details. What is not known is shown as "[lengkapi: ...]" and
never filled in by guessing.
"""

import re

STYLES = ("apa", "ieee")
# Names that are not a person, and so have no surname.
_ORGANISATION = re.compile(
    r"\b(kementerian|menteri|badan|dinas|pemerintah|republik|universitas|institut|lembaga|pusat|asosiasi|"
    r"perhimpunan|perpustakaan|direktorat|dewan|pt|yayasan|world|organi[sz]ation|agency|association|ministry|"
    r"university|institute|committee|council|department|who|unesco|unicef|iso|ieee)\b",
    re.I,
)


def _split(name: str) -> tuple[str, str]:
    """Family name and given names. "Budi Santoso" and "Santoso, Budi" mean the same."""
    name = " ".join(name.split())
    if "," in name:
        family, _, given = name.partition(",")
        return family.strip(), given.strip()
    if _ORGANISATION.search(name) or " " not in name:
        return name, ""
    given, _, family = name.rpartition(" ")
    return family, given


def _initials(given: str) -> str:
    return " ".join(f"{part[0].upper()}." for part in re.findall(r"[^\W\d_]+", given))


def _identity(details: dict) -> str:
    """The same work read from a file and found online is one entry in the list."""
    title = " ".join(re.findall(r"\w+", details["title"].casefold()))
    return f"{title}|{details['year']}" if title else f"file|{details['file']}"


def _short(details: dict) -> str:
    names = [_split(author)[0] for author in details["authors"]]
    if len(names) > 2:
        return f"{names[0]} dkk."
    if names:
        return " & ".join(names)
    title = details["title"].split()
    return f"“{' '.join(title[:5])}{'…' if len(title) > 5 else ''}”" if title else details["file"]


def missing(details: dict) -> list[str]:
    names = {"authors": "penulis", "year": "tahun", "title": "judul"}
    return [name for key, name in names.items() if not details[key]]


def cite(works: list[dict]) -> dict:
    """Citations for `works`, which are in the order the text uses them.
    Gives per style the marks (one for each work) and the reference list."""
    keys = [_identity(work) for work in works]
    unique = dict(zip(reversed(keys), reversed(works)))  # The first mention wins.
    order = list(dict.fromkeys(keys))

    # Two works by the same author in the same year become 2021a and 2021b.
    same: dict[tuple, list[str]] = {}
    for key in sorted(order, key=lambda key: unique[key]["title"].casefold()):
        same.setdefault((_short(unique[key]), unique[key]["year"]), []).append(key)
    years = {}
    for (_, year), group in same.items():
        for number, key in enumerate(group):
            letter = chr(ord("a") + number) if len(group) > 1 and number < 26 else ""
            years[key] = f"{year}{letter}" if year else "t.t." + (f"-{letter}" if letter else "")

    apa = {key: f"({_short(unique[key])}, {years[key]})" for key in order}
    ieee = {key: f"[{number}]" for number, key in enumerate(order, start=1)}
    entries = [_apa(unique[key], years[key]) for key in order]
    return {
        "marks": [{"apa": apa[key], "ieee": ieee[key]} for key in keys],
        "references": {
            "apa": sorted(entries, key=lambda entry: entry.casefold().lstrip("[“")),
            "ieee": [f"{ieee[key]} {_ieee(unique[key])}" for key in order],
        },
    }


def _place(details: dict, volume: str) -> str:
    return ", ".join(filter(None, [details["venue"] or details["publisher"], volume]))


def _link(details: dict) -> str:
    return f"https://doi.org/{details['doi']}" if details["doi"] else ""


def _gaps(details: dict) -> str:
    """Where the entry cannot be complete, the student has to fill it in."""
    lacking = missing(details)
    if not details["venue"] and not details["publisher"]:
        lacking.append("nama jurnal atau penerbit")
    file = f", file {details['file']}" if details["file"] else ""
    return f"[lengkapi: {', '.join(lacking)}{file}]" if lacking else ""


def _apa(details: dict, year: str) -> str:
    names = []
    for author in details["authors"]:
        family, given = _split(author)
        names.append(f"{family}, {_initials(given)}" if given else family)
    if len(names) > 20:
        who = ", ".join(names[:19]) + ", … " + names[-1]
    else:
        who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + f", & {names[-1]}" if names else ""
    issue = f"({details['issue']})" if details["issue"] else ""
    place = _place(details, ", ".join(filter(None, [details["volume"] + issue, details["pages"]])))
    title = details["title"]
    if not who:  # Then the title comes first.
        return _join(title, f"({year})", place, _link(details), _gaps(details))
    return _join(who, f"({year})", title, place, _link(details), _gaps(details))


def _ieee(details: dict) -> str:
    names = []
    for author in details["authors"]:
        family, given = _split(author)
        names.append(f"{_initials(given)} {family}".strip())
    if len(names) > 6:
        who = f"{names[0]} dkk."
    elif len(names) > 1:
        who = ", ".join(names[:-1]) + f" dan {names[-1]}"
    else:
        who = "".join(names)
    volume = [
        f"vol. {details['volume']}" if details["volume"] else "",
        f"no. {details['issue']}" if details["issue"] else "",
        f"hlm. {details['pages']}" if details["pages"] else "",
        str(details["year"] or ""),
    ]
    place = _place(details, ", ".join(filter(None, volume)))
    title = details["title"].rstrip(".")
    if title:
        title = f"“{title}{'' if title.endswith(('?', '!')) else ',' if place else '.'}”"
    text = " ".join(filter(None, [f"{who}," if who else "", title, place]))
    doi = f"doi: {details['doi']}" if details["doi"] else ""
    return _join(text, doi, _gaps(details))


def _join(*parts: str) -> str:
    """Sentences with one full stop each; links and gaps get none."""
    done = []
    for part in filter(None, parts):
        plain = part.startswith(("http", "doi:", "[lengkapi")) or part.endswith((".", "?", "!", ".”", "?”", "!”"))
        done.append(part if plain else f"{part}.")
    return " ".join(done)
