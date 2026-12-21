"""Veille EDGAR : annonces de convertibles déposées à la SEC (recherche plein texte).

La recherche plein texte d'EDGAR (``efts.sec.gov``) couvre les dépôts depuis 2001.
On interroge les 8-K des derniers jours avec quelques requêtes ciblées et on classe
chaque dépôt par la première requête qui le trouve. La SEC exige un User-Agent qui
identifie l'expéditeur (nom et adresse e-mail) : variable ``SEC_USER_AGENT``.
"""

import html
import json
import re
import time
import urllib.error
import urllib.parse
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
PAUSE = 0.25  # secondes entre requêtes ; la SEC autorise 10 requêtes par seconde

QUERIES: tuple[tuple[str, str], ...] = (
    ("pricing", '"pricing of" "convertible senior notes"'),
    ("offering", '"proposed offering" "convertible senior notes"'),
    ("redemption", '"notice of redemption" "convertible"'),
    ("redemption", '"calls for redemption" "convertible notes"'),
    ("repurchase", '"convertible senior notes" "privately negotiated" repurchase'),
    ("exchange", '"exchange" "convertible senior notes" "privately negotiated"'),
)
"""(catégorie, requête) dans l'ordre de priorité du classement."""

LABELS = {
    "pricing": "Émission placée",
    "offering": "Émission annoncée",
    "redemption": "Remboursement anticipé",
    "repurchase": "Rachat",
    "exchange": "Échange",
}

_NAME = re.compile(r"^(?P<name>.*?)\s*(?:\((?P<ticker>[A-Z0-9.\-, ]+)\))?\s*\(CIK \d+\)\s*$")


@dataclass(frozen=True, slots=True)
class Filing:
    """Un dépôt trouvé."""

    adsh: str
    category: str
    label: str
    company: str
    ticker: str
    cik: str
    form: str
    filed: str
    url: str
    tracked: bool = False
    document: str = ""
    """Adresse du document trouvé par la recherche (souvent le communiqué, pièce 99.1)."""

    def as_dict(self) -> dict[str, Any]:
        """Forme JSON."""
        return asdict(self)


def split_display_name(text: str) -> tuple[str, str]:
    """``"Strategy Inc  (MSTR)  (CIK 0001050446)"`` → ``("Strategy Inc", "MSTR")``."""
    m = _NAME.match(text.strip())
    if not m:
        return text.strip(), ""
    ticker = (m.group("ticker") or "").split(",")[0].strip()
    return m.group("name").strip(), ticker


def filing_url(cik: str, adsh: str) -> str:
    """Page d'index du dépôt sur sec.gov."""
    return (
        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/"
        f"{adsh}-index.htm"
    )


def document_url(cik: str, adsh: str, filename: str) -> str:
    """Adresse d'un document d'un dépôt."""
    return (
        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/"
        f"{urllib.parse.quote(filename)}"
    )


def search_url(query: str, start: date, end: date, forms: str = "8-K") -> str:
    """URL de la recherche plein texte."""
    params = {
        "q": query,
        "forms": forms,
        "dateRange": "custom",
        "startdt": start.isoformat(),
        "enddt": end.isoformat(),
    }
    return f"{SEARCH_URL}?{urllib.parse.urlencode(params)}"


def parse_hits(
    payload: Mapping[str, Any], category: str, tracked_ciks: Iterable[str] = ()
) -> list[Filing]:
    """Dépôts d'une réponse JSON de la recherche plein texte."""
    tracked = {c.lstrip("0") for c in tracked_ciks if c}
    out = []
    for hit in payload.get("hits", {}).get("hits", []):
        src = hit.get("_source", {})
        adsh = src.get("adsh") or str(hit.get("_id", "")).split(":")[0]
        ciks = src.get("ciks") or [""]
        names = src.get("display_names") or [""]
        if not adsh or not ciks[0]:
            continue
        company, ticker = split_display_name(names[0])
        doc = str(hit.get("_id", "")).partition(":")[2]
        out.append(
            Filing(
                adsh=adsh,
                category=category,
                label=LABELS.get(category, category),
                company=company,
                ticker=ticker,
                cik=ciks[0],
                form=str(src.get("form") or src.get("file_type") or ""),
                filed=str(src.get("file_date", "")),
                url=filing_url(ciks[0], adsh),
                tracked=any(c.lstrip("0") in tracked for c in ciks),
                document=document_url(ciks[0], adsh, doc) if doc else "",
            )
        )
    return out


def merge(groups: Iterable[list[Filing]], limit: int) -> list[Filing]:
    """Un dépôt par numéro (première catégorie gagnante), suivis d'abord, puis les plus récents."""
    seen: dict[str, Filing] = {}
    for group in groups:
        for f in group:
            seen.setdefault(f.adsh, f)
    ordered = sorted(seen.values(), key=lambda f: f.filed, reverse=True)
    ordered.sort(key=lambda f: not f.tracked)
    return ordered[:limit]


Fetcher = Callable[[str], bytes]


def describe(exc: Exception) -> str:
    """Message d'erreur lisible ; pour une erreur HTTP, le code et le début de la réponse."""
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read()[:400].decode("utf-8", "replace")
        except Exception:
            body = ""
        finally:
            exc.close()
        body = " ".join(re.sub(r"<[^>]+>", " ", body).split())[:200]
        return f"HTTP {exc.code}" + (f" ({body})" if body else "")
    return str(exc)


def search(
    user_agent: str,
    today: date,
    lookback_days: int,
    tracked_ciks: Iterable[str] = (),
    limit: int = 25,
    fetch: Fetcher | None = None,
    errors: list[str] | None = None,
) -> list[Filing]:
    """Interroge EDGAR pour chaque requête de :data:`QUERIES` et fusionne les résultats.

    Une requête en échec est notée dans ``errors`` sans arrêter les autres ; si toutes
    échouent (ou si la SEC refuse l'identification), une erreur est levée.
    """
    from cbwatch import net

    def default_fetch(url: str) -> bytes:
        return net.get(url, headers={"User-Agent": user_agent, "Accept": "application/json"})

    get = fetch or default_fetch
    ciks = list(tracked_ciks)
    start = today - timedelta(days=lookback_days)
    groups = []
    failures = []
    for category, query in QUERIES:
        try:
            data = get(search_url(query, start, today))
            if b"Undeclared Automated Tool" in data[:5000]:
                raise PermissionError("la SEC a refusé la requête : vérifier SEC_USER_AGENT")
            groups.append(parse_hits(json.loads(data), category, ciks))
        except PermissionError:
            raise
        except Exception as exc:
            failures.append(f"EDGAR, requête {category} {query!r} : {describe(exc)}")
        time.sleep(PAUSE if fetch is None else 0)
    if errors is not None:
        errors.extend(failures)
    if not groups and failures:
        raise RuntimeError(f"toutes les requêtes ont échoué ({len(failures)})")
    return merge(groups, limit)


# --------------------------------------------------------- lecture du communiqué

_BLOCK = re.compile(r"<\s*(br|/p|/div|/tr|/h\d|/li|/table|p|div|tr|h\d|li)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.I | re.S)

TERMS: dict[str, tuple[re.Pattern[str], ...]] = {
    "amount": (
        re.compile(r"(\$\s?[\d,.]+\s(?:million|billion))\s+aggregate principal amount", re.I),
    ),
    "coupon": (
        re.compile(r"(?:interest|accrue)[^.]{0,60}?rate of ([\d.]+%)", re.I),
        re.compile(r"([\d.]+%) convertible senior notes", re.I),
    ),
    "maturity": (
        re.compile(r"mature on ([A-Z][a-z]+ \d{1,2}, \d{4})", re.I),
        re.compile(r"notes due (20\d\d)", re.I),
    ),
    "premium": (re.compile(r"premium of (?:approximately )?([\d.]+%)", re.I),),
    "conversion_price": (
        re.compile(r"conversion price of (?:approximately )?(\$\s?[\d,.]*\d)", re.I),
    ),
}
"""Motifs des modalités, du plus précis au plus général."""


def html_to_text(raw: str) -> str:
    """Texte d'un document HTML, un paragraphe par ligne."""
    text = re.sub(r"\s+", " ", _SCRIPT.sub(" ", raw))  # les retours à la ligne du source
    text = _BLOCK.sub("\n", text)
    text = html.unescape(_TAG.sub(" ", text)).replace("\xa0", " ")
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def document_details(raw_html: str) -> dict[str, str]:
    """Titre, présentation de l'émetteur (« About … ») et modalités lus dans un communiqué."""
    text = html_to_text(raw_html)
    lines = text.split("\n")
    out: dict[str, str] = {}
    for line in lines[:40]:
        if (
            20 < len(line) < 220
            and re.search(r"announc|pric|offering|redemption|repurchase|exchange", line, re.I)
            and re.search(r"convertible|exchangeable|notes|debentures", line, re.I)
            and not re.match(r"(exhibit|item|form|date of report|check the)", line, re.I)
        ):
            out["title"] = line
            break
    for i, line in enumerate(lines):
        if re.fullmatch(r"about [^.]{2,80}", line, re.I) and i + 1 < len(lines):
            out["about"] = lines[i + 1][:600]
            break
    for name, patterns in TERMS.items():
        for pattern in patterns:
            m = pattern.search(text)
            if m:
                out[name] = m.group(1).replace("$ ", "$")
                break
    return out
