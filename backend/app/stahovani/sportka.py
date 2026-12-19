"""Zdroj tahů Sportky: archiv výsledků na sportkasazka.cz (obyčejné HTTP, bez prohlížeče).

Převzato z místního skriptu `legacy/legacy/scraper/sportka_scraper.py` (requests + BeautifulSoup):
stránka `/vysledky-archiv/` ukazuje poslední tažení („Poslední tažení: Pátek 18.12.2026“) s bloky
„1. TAH“, „2. TAH“ (6 čísel + dodatkové) a „ŠANCE“. Navíc oproti původnímu skriptu: když je `od`
starší než poslední tažení, dotáhne i stránky jednotlivých dnů `/vysledky-YYYY-MM-DD/` (odkazy
z kalendáře archivu), aby se výpadek o pár dní dohnal.

Jeden den Sportky = dva tahy: line 1 / slot `tah1` a line 2 / slot `tah2` se stejným `source_id`.
"""
import logging
import re
import urllib.request
from datetime import date, datetime, time
from html.parser import HTMLParser

from app.sources.types import VstupniTah
from app.stahovani import registruj_zdroj

log = logging.getLogger(__name__)

ZAKLAD_URL = "https://www.sportkasazka.cz"
URL_ARCHIVU = f"{ZAKLAD_URL}/vysledky-archiv/"
HLAVICKY = {  # stejné jako původní skript
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "cs-CZ,cs;q=0.9",
}
TIMEOUT = 20
MAX_VELIKOST = 5 * 1024 * 1024  # stránka má desítky kB; větší odpověď je chyba zdroje
# Čas tahu v DB: stejný jako u dosavadních tahů Sportky, aby se shodovaly i podle (čas, slot, řádek).
CAS_TAHU = time(19, 0)
MAX_DNU_ZPETNE = 31  # nejvýš tolik stránek jednotlivých dnů za jeden běh

_DATUM_POSLEDNIHO = re.compile(r"Poslední tažení:[^\d]*(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d{2})")
_TAH1 = re.compile(r"1\.\s*TAH(.*?)2\.\s*TAH", re.DOTALL)
_TAH2 = re.compile(r"2\.\s*TAH(.*?)(?:Ve hře Šance|ŠANCE|Celkem vsazeno|Tabulka výher)", re.DOTALL)
_SANCE = re.compile(r"ŠANCE\s*([\d\s]{6,25})")
_ODKAZ_DNE = re.compile(r'href="/vysledky-(\d{4}-\d{2}-\d{2})/"')


class ChybaFormatu(ValueError):
    """Stránka nemá očekávanou podobu (změna webu)."""


class _Text(HTMLParser):
    """Text stránky po řádcích bez skriptů a stylů (obdoba soup.get_text("\\n", strip=True))."""

    def __init__(self):
        super().__init__()
        self.casti: list[str] = []
        self._preskoc = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._preskoc += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._preskoc:
            self._preskoc -= 1

    def handle_data(self, data):
        if not self._preskoc and data.strip():
            self.casti.append(data.strip())


def text_stranky(html: str) -> str:
    """Viditelný text HTML stránky, jeden kus textu na řádek."""
    parser = _Text()
    parser.feed(html)
    parser.close()
    return "\n".join(parser.casti)


def _cisla(blok: str) -> list[int]:
    return [int(x) for x in re.findall(r"\b\d{1,2}\b", blok)]


def rozeber_tahy(text: str, den: date) -> list[VstupniTah]:
    """Oba tahy jednoho dne z textu stránky (od prvního „1. TAH“)."""
    m1, m2 = _TAH1.search(text), _TAH2.search(text)
    if not (m1 and m2):
        raise ChybaFormatu(f"Sportka {den}: nenalezeny bloky 1. TAH / 2. TAH")
    tah1, tah2 = _cisla(m1.group(1)), _cisla(m2.group(1))
    if len(tah1) < 7 or len(tah2) < 7:
        raise ChybaFormatu(f"Sportka {den}: neúplná čísla 1. tah={tah1}, 2. tah={tah2}")
    sance = _SANCE.search(text, m2.end(1))
    meta_spolecna = {"zdroj": "sportkasazka"}
    if sance:
        cislice = re.findall(r"\d", sance.group(1))[:6]
        if len(cislice) == 6:
            meta_spolecna["sance"] = "".join(cislice)
    drawn_at = datetime.combine(den, CAS_TAHU)
    return [
        VstupniTah(game="sportka", source_id=f"sportkasazka|{den.isoformat()}", line=radek, drawn_at=drawn_at,
                   slot=f"tah{radek}", numbers={"main": cisla[:6]}, meta={**meta_spolecna, "dodatkove": cisla[6]})
        for radek, cisla in ((1, tah1), (2, tah2))
    ]


def rozeber_archiv(html: str) -> tuple[date, list[VstupniTah], list[date]]:
    """Stránka archivu → (den posledního tažení, jeho dva tahy, dny tažení z kalendáře)."""
    text = text_stranky(html)
    m = _DATUM_POSLEDNIHO.search(text)
    if not m:
        raise ChybaFormatu("Sportka: nenalezeno datum posledního tažení")
    den = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    tahy = rozeber_tahy(text[m.end():], den)
    dny = sorted({date.fromisoformat(d) for d in _ODKAZ_DNE.findall(html)})
    return den, tahy, dny


def rozeber_stranku_dne(html: str, den: date) -> list[VstupniTah]:
    """Stránka jednoho dne `/vysledky-YYYY-MM-DD/` → dva tahy."""
    return rozeber_tahy(text_stranky(html), den)


def stahni_stranku(url: str) -> str:
    """GET stránky; chyba HTTP nebo sítě i příliš velká odpověď propadne jako výjimka."""
    pozadavek = urllib.request.Request(url, headers=HLAVICKY)
    with urllib.request.urlopen(pozadavek, timeout=TIMEOUT) as odpoved:  # noqa: S310  pevná https adresa
        obsah = odpoved.read(MAX_VELIKOST + 1)
        if len(obsah) > MAX_VELIKOST:
            raise ValueError(f"{url}: odpověď je větší než {MAX_VELIKOST} B")
        return obsah.decode(odpoved.headers.get_content_charset() or "utf-8")


@registruj_zdroj
class ZdrojSportka:
    """Poslední tažení z archivu sportkasazka.cz, případně i starší dny od `od`."""

    hra = "sportka"

    def __init__(self, nacti=stahni_stranku):
        self.nacti = nacti  # pro testy: funkce url -> HTML

    def stahni(self, od: datetime | None) -> list[VstupniTah]:
        posledni, tahy, dny = rozeber_archiv(self.nacti(URL_ARCHIVU))
        if od is not None:
            starsi = [d for d in dny if od.date() <= d < posledni]
            if len(starsi) > MAX_DNU_ZPETNE:
                log.warning("Sportka: od %s chybí %d dní tažení, stahuji jen posledních %d",
                            od.date(), len(starsi), MAX_DNU_ZPETNE)
                starsi = starsi[-MAX_DNU_ZPETNE:]
            for den in starsi:
                tahy += rozeber_stranku_dne(self.nacti(f"{ZAKLAD_URL}/vysledky-{den.isoformat()}/"), den)
        return [t for t in tahy if od is None or t.drawn_at >= od]
