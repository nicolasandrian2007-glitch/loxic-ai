"""Open catalogues of academic papers. Besides cloud.py the only code that uses the internet.

It sends search words, DOIs and references the user typed. Never pass it text from the
user's documents. No name or email address is sent either, and only OpenAlex gets a key,
if the user saved one: it allows ten times as many searches a day.
"""

import html
import re
import threading
import time
from urllib.parse import quote, urljoin, urlsplit

import httpx

from . import vault
from .errors import AppError

NAMES = {"crossref": "Crossref", "openalex": "OpenAlex", "doaj": "DOAJ", "doi": "doi.org"}
_HOSTS = {"crossref": "api.crossref.org", "openalex": "api.openalex.org", "doaj": "doaj.org", "doi": "doi.org"}
# doi.org sends us on to the registry that issued the DOI. Go nowhere else.
_REGISTRIES = {"api.crossref.org", "data.crosscite.org", "api.datacite.org", "data.datacite.org", "data.medra.org"}
# Seconds between requests. Crossref allows one search per second and one request at a time.
_PAUSE = {"crossref": 1.05, "openalex": 0.15, "doaj": 0.5, "doi": 0.25}
# Seconds to wait before each attempt.
_RETRIES = (0, 2, 5)
_locks = {name: threading.Lock() for name in NAMES}
_last = dict.fromkeys(NAMES, 0.0)

CSL = {"Accept": "application/vnd.citationstyles.csl+json"}
KINDS = {
    "journal-article": "jurnal", "article-journal": "jurnal", "review": "jurnal", "article": "jurnal",
    "proceedings-article": "prosiding", "paper-conference": "prosiding", "proceedings": "prosiding",
    "conference-paper": "prosiding",
    "book": "buku", "monograph": "buku", "edited-book": "buku", "reference-book": "buku", "book-chapter": "buku",
    "chapter": "buku", "reference-entry": "buku",
    "dissertation": "skripsi", "thesis": "skripsi",
    "posted-content": "pracetak", "preprint": "pracetak",
}  # fmt: skip
# Zenodo, Figshare, ResearchGate and OSF: anyone can upload there, whatever type they choose.
_SELF_UPLOADED = ("10.5281/", "10.6084/", "10.13140/", "10.17605/")
_PREPRINTS = ("10.48550/", "10.2139/ssrn")  # arXiv and SSRN
_NOT_A_WORK = {"journal", "journal-issue", "journal-volume", "component", "peer-review", "grant", "paratext", "erratum"}


class Unavailable(Exception):
    """The catalogue did not answer, so nothing is known. Not the same as "not found"."""

    def __init__(self, name: str, used_up: bool = False):
        super().__init__(name)
        self.name, self.used_up = name, used_up


def _request(name: str, url: str, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
    """One polite GET. Raises Unavailable unless the answer is 200, a redirect or 404."""
    used_up = False
    with _locks[name]:
        for wait in _RETRIES:
            time.sleep(max(wait, _last[name] + _PAUSE[name] - time.monotonic(), 0))
            try:
                # A new client each time, so no cookies are kept.
                answer = httpx.get(url, params=params, headers=headers, timeout=25, follow_redirects=False)
            except httpx.ConnectError:
                break  # No internet: waiting does not help.
            except httpx.HTTPError:
                continue
            finally:
                _last[name] = time.monotonic()
            if answer.status_code in (200, 301, 302, 303, 307, 404):
                return answer
            used_up = answer.status_code == 429 and answer.headers.get("x-ratelimit-remaining") == "0"
            # Free services also refuse for a moment when they are busy.
            if used_up or answer.status_code not in (429, 500, 502, 503, 504):
                break
    raise Unavailable(name, used_up)


def _json(name: str, path: str, params: dict | None = None, headers: dict | None = None) -> dict:
    answer = _request(name, f"https://{_HOSTS[name]}{path}", params, headers)
    try:
        data = answer.json()
    except ValueError:
        raise Unavailable(name) from None
    if answer.status_code != 200 or not isinstance(data, dict):
        raise Unavailable(name)
    return data


def _openalex_key(key: str | None = None) -> dict | None:
    # In a header, so that it never ends up in an address or a log.
    key = key or vault.key_of("openalex")
    return {"Authorization": f"Bearer {key}"} if key else None


def check_key(key: str) -> None:
    """Raises an error for the user unless OpenAlex accepts this key."""
    try:
        answer = httpx.get("https://api.openalex.org/rate-limit", headers=_openalex_key(key), timeout=20)
    except httpx.HTTPError:
        raise AppError(503, "OpenAlex tidak bisa dihubungi. Periksa internet Anda, lalu coba lagi.") from None
    if answer.status_code in (400, 401, 403):
        raise AppError(422, "OpenAlex menolak kunci ini. Periksa lagi, atau buat kunci baru.")
    if answer.status_code != 200:
        raise AppError(503, "OpenAlex sedang terganggu. Coba lagi nanti.")


# Searching


def search(name: str, query: str, count: int = 20) -> list[dict]:
    # Only words: DOAJ rejects signs, and AND/OR/NOT in capitals would be commands.
    words = " ".join(re.findall(r"[\w-]*\w", query)).lower()[:300]
    if not words:
        return []
    if name == "crossref":
        items = _json(name, "/works", {"query.bibliographic": words, "rows": count})["message"]["items"]
        return _all(from_crossref, items)
    if name == "openalex":
        return _all(from_openalex, _json(name, "/works", {"search": words, "per-page": count}, _openalex_key())["results"])
    return _all(
        from_doaj, _json(name, f"/api/search/articles/{quote(words, safe='')}", {"pageSize": count})["results"]
    )


def _all(read, items: list[dict]) -> list[dict]:
    records = []
    for item in items:
        try:
            record = read(item)
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            continue  # One odd entry must not hide the others.
        if record and record["title"]:
            records.append(record)
    return records


# Looking up DOIs


def registered(dois: list[str]) -> tuple[dict[str, dict], list[str]]:
    """What the registries say about these DOIs. A DOI that is in neither result is not
    registered. The second result lists those that could not be checked."""
    found: dict[str, dict] = {}
    failed: list[str] = []
    listable = [doi for doi in dois if "," not in doi]
    for start in range(0, len(listable), 25):
        part = listable[start : start + 25]
        try:
            data = _json("crossref", "/works", {"filter": ",".join(f"doi:{doi}" for doi in part), "rows": len(part)})
        except Unavailable:
            continue  # doi.org can still answer.
        found |= {record["doi"]: record for record in _all(from_crossref, data["message"]["items"])}
    for doi in dois:
        if doi in found:
            continue
        try:
            record = _resolve(doi)
        except Unavailable:
            failed.append(doi)
            continue
        if record:
            found[doi] = record
    return found, failed


def _resolve(doi: str) -> dict | None:
    """Ask doi.org, which knows the DOIs of every registry."""
    answer = _request("doi", f"https://doi.org/{quote(doi, safe='/')}", headers=CSL)
    if answer.status_code == 404:
        return None
    for _ in range(3):
        if answer.status_code == 200:
            break
        target = urljoin(str(answer.url), answer.headers.get("location", ""))
        if urlsplit(target).scheme != "https" or urlsplit(target).hostname not in _REGISTRIES:
            raise Unavailable("doi")  # Registered, but its data cannot be read.
        answer = _request("doi", target, headers=CSL)
    try:
        records = _all(from_crossref, [answer.json()])
    except ValueError:
        records = []
    if not records:
        raise Unavailable("doi")
    return {**records[0], "doi": doi, "found_in": ["doi"]}


# Reading answers. Every catalogue ends up in the same form.


def plain(text: object) -> str:
    """Titles and abstracts come with tags, entities and stray line breaks."""
    if not isinstance(text, str):
        return ""
    for _ in range(2):  # Some are escaped twice.
        text = html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>", " ", text))
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", text).split())


def web_address(address: object) -> str | None:
    """Shown as a link, so it must not be able to run anything."""
    if not isinstance(address, str) or len(address) > 1000:
        return None
    try:
        parts = urlsplit(address.strip())
    except ValueError:
        return None
    return address.strip() if parts.scheme in ("http", "https") and parts.hostname else None


DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)


def find_doi(text: object) -> str | None:
    match = DOI.search(text) if isinstance(text, str) else None
    if match is None:
        return None
    doi = match.group().rstrip(".,;:'”’]}")
    while doi.endswith(")") and doi.count(")") > doi.count("("):
        doi = doi[:-1].rstrip(".,;:")
    return doi.lower()


def _record(source: str, **values) -> dict:
    record = {
        "doi": None, "title": "", "other_titles": [], "authors": [], "year": None, "venue": "", "kind": "lainnya",
        "volume": "", "issue": "", "pages": "", "publisher": "", "url": None, "pdf_url": None, "abstract": "",
        "retracted": False, "suspicious": False, "found_in": [source],
    }  # fmt: skip
    record.update(values)
    record["title"] = record["title"][:500]
    if (record["doi"] or "").startswith(_SELF_UPLOADED):
        record["kind"] = "lainnya"
    elif (record["doi"] or "").startswith(_PREPRINTS):
        record["kind"] = "pracetak"
    record["abstract"] = re.sub(r"^(abstract|abstrak)\b[\s:.]*", "", record["abstract"], flags=re.I)[:4000]
    if re.match(r"(retracted|withdrawn)\b", record["title"], re.I):
        record["retracted"] = True
    return record


def _first(value: object) -> str:
    return plain(value[0] if isinstance(value, list) and value else value)


def _number(value: object) -> str:
    return plain(str(value)) if isinstance(value, (str, int)) else ""


def _year(value: object) -> int | None:
    match = re.search(r"\b(1[5-9]|20)\d\d\b", str(value))
    return int(match.group()) if match else None


def _venue(name: str) -> str:
    return "" if name.casefold() in ("ssrn electronic journal", "") else name


def from_crossref(item: dict) -> dict | None:
    """Also reads what doi.org gives, which is nearly the same form."""
    if item.get("type") in _NOT_A_WORK:
        return None
    titles = item.get("title") if isinstance(item.get("title"), list) else [item.get("title")]
    titles = [plain(title) for title in [*titles, *(item.get("original-title") or [])] if plain(title)]
    if not titles:
        return None
    subtitle = _first(item.get("subtitle"))
    title = titles[0]
    if subtitle and subtitle.casefold() not in title.casefold():
        title = f"{title}: {subtitle}"
    authors = []
    for author in item.get("author") or []:
        family, given = plain(author.get("family")), plain(author.get("given"))
        # Many Indonesians have one name, which publishers then fill in twice.
        name = f"{family}, {given}" if family and given and given != family and given != "-" else family or given
        authors.append(name or plain(author.get("name") or author.get("literal")))
    doi = find_doi(item.get("DOI"))
    # DataCite calls any text an "article".
    kind = "lainnya" if item.get("type") == "article" else KINDS.get(item.get("type"), "lainnya")
    return _record(
        "crossref",
        doi=doi,
        title=title,
        other_titles=titles[1:],
        authors=[name for name in authors if name],
        year=_year((item.get("issued") or {}).get("date-parts") or ""),
        venue=_venue(_first(item.get("container-title"))),
        kind=kind,
        volume=_number(item.get("volume")),
        issue=_number(item.get("issue")),
        pages=_number(item.get("page")),
        publisher=plain(item.get("publisher")),
        url=f"https://doi.org/{quote(doi, safe='/')}" if doi else None,
        abstract=plain(item.get("abstract")),
        retracted=any(
            update.get("type") in ("retraction", "withdrawal", "removal") for update in item.get("updated-by") or []
        ),
    )


def from_openalex(item: dict) -> dict | None:
    if item.get("type") in _NOT_A_WORK or item.get("is_paratext"):
        return None
    place = item.get("primary_location") or {}
    source = place.get("source") or {}
    kind = KINDS.get(item.get("type"), "lainnya")
    if kind == "jurnal" and source.get("type") == "conference":
        kind = "prosiding"
    elif kind == "jurnal" and source.get("type") != "journal":
        kind = "lainnya"  # OpenAlex calls loose files in a repository an article too.
    biblio = item.get("biblio") or {}
    pages = "-".join(dict.fromkeys(filter(None, (biblio.get("first_page"), biblio.get("last_page")))))
    words: dict[int, str] = {}
    for word, positions in (item.get("abstract_inverted_index") or {}).items():
        words |= dict.fromkeys(positions, word)
    doi = find_doi(item.get("doi"))
    best = item.get("best_oa_location") or {}
    return _record(
        "openalex",
        doi=doi,
        title=plain(item.get("title")),
        authors=[
            name for a in item.get("authorships") or [] if (name := plain((a.get("author") or {}).get("display_name")))
        ],
        year=item.get("publication_year"),
        venue=plain(source.get("display_name")),
        kind=kind,
        volume=_number(biblio.get("volume")),
        issue=_number(biblio.get("issue")),
        pages=_number(pages),
        url=(f"https://doi.org/{quote(doi, safe='/')}" if doi else None)
        or web_address(place.get("landing_page_url"))
        or web_address(item.get("id")),
        pdf_url=web_address(best.get("pdf_url")),
        abstract=plain(" ".join(words[position] for position in sorted(words))),
        retracted=item.get("is_retracted") is True,
        suspicious=source.get("is_suspected_hijacked") is True,
    )


def from_doaj(item: dict) -> dict | None:
    paper = item["bibjson"]
    journal = paper.get("journal") or {}
    ids = [found.get("id") for found in paper.get("identifier") or [] if str(found.get("type")).lower() == "doi"]
    links = [web_address(link.get("url")) for link in paper.get("link") or [] if link.get("type") == "fulltext"]
    doi = find_doi(ids[0]) if ids else None
    pages = "-".join(dict.fromkeys(filter(None, (paper.get("start_page"), paper.get("end_page")))))
    return _record(
        "doaj",
        doi=doi,
        title=plain(paper.get("title")),
        authors=[name for author in paper.get("author") or [] if (name := plain(author.get("name")))],
        year=_year(paper.get("year")),
        venue=plain(journal.get("title")),
        kind="jurnal",
        volume=_number(journal.get("volume")),
        issue=_number(journal.get("number")),
        pages=_number(pages),
        publisher=plain(journal.get("publisher")),
        url=(f"https://doi.org/{quote(doi, safe='/')}" if doi else None) or next(filter(None, links), None),
        # DOAJ only lists journals whose full text is free to read.
        pdf_url=next(filter(None, links), None),
        abstract=plain(paper.get("abstract")),
    )


def problem(failure: Unavailable) -> str:
    name = NAMES[failure.name]
    if failure.used_up:
        return f"Batas gratis {name} untuk hari ini sudah habis. Coba lagi besok."
    return f"{name} tidak merespons."


def nothing_answered() -> AppError:
    return AppError(503, "Katalog jurnal tidak bisa dihubungi. Periksa koneksi internet, lalu coba lagi.")
