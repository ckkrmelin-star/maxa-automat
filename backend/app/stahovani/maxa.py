"""Zdroj tahů MAXA (denní loterie): REST API maxa.cz volané z headless Chromia přes Selenium.

Převzato z místního skriptu `legacy/legacy/scraper/maxa_scraper_MAXA2_2026-12-09.py` (ten spouštějí
naplánované úlohy ve 14:25 a 18:25). REST API vrací bez relace nastavené JavaScriptem stránky
`401 Unauthenticated`, proto postup stejný jako původní skript:

1. headless Chrome se stejnými přepínači a User-Agentem,
2. načíst https://www.maxa.cz/archiv-vysledku/denni, počkat 5 s, odkliknout lištu cookies,
3. volat `fetch(..., {credentials: 'include'})` z kontextu stránky na
   `/rest/maxa/v4/statistics/draws/grouped?from=…&to=…&lotteryType=DAILY&page=…&size=200`.

Převod času tahu na pražský místní čas (API může vracet UTC se „Z“ nebo s posunem) je převzatý
z novější verze `maxa_scraper_maxa3_2026-08-27.py`. Selenium se importuje až uvnitř `stahni`,
API proces ho nepotřebuje.
"""
import logging
import os
import tempfile
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.importer import MAXA_SLOT_TIMES
from app.sources.types import VstupniTah
from app.stahovani import registruj_zdroj

log = logging.getLogger(__name__)

PRAHA = ZoneInfo("Europe/Prague")
URL_STRANKY = "https://www.maxa.cz/archiv-vysledku/denni"
URL_API = "https://www.maxa.cz/rest/maxa/v4/statistics/draws/grouped"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
PREPINACE_CHROMU = ("--headless=new", "--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
                    "--window-size=1920,1080", f"--user-agent={USER_AGENT}")
# Chromium a chromedriver z balíčků Debianu v obrazu; mimo obraz je najde Selenium Manager sám.
CHROMIUM = os.environ.get("APP_CHROMIUM", "/usr/bin/chromium")
CHROMEDRIVER = os.environ.get("APP_CHROMEDRIVER", "/usr/bin/chromedriver")
TLACITKA_COOKIES = ("//button[contains(text(),'CHVÁLIT')] | //button[contains(text(),'ROZUM')] | "
                    "//button[contains(text(),'Souhlasím')] | //button[contains(text(),'Přijmout')]")
FETCH_JS = """
    var done = arguments[arguments.length - 1];
    fetch(arguments[0], {method:'GET', credentials:'include',
        headers:{'Accept':'application/json','Accept-Language':'cs-CZ,cs;q=0.9'}})
    .then(r => r.ok ? r.json().then(d=>done({ok:true,data:d})) : done({error:r.status}))
    .catch(e => done({error:e.toString()}));
"""
VELIKOST_STRANKY = 200  # dní na stránku API
BLOK_DNU = 365  # celá historie (od=None) se stahuje po ročních blocích jako v původním skriptu
MAX_LET = 30
PRAZDNYCH_BLOKU_NA_KONEC = 3
TYPY_TAHU = {"AFTERNOON": "odpoledne", "EVENING": "vecer"}


class ChybaMaxa(RuntimeError):
    """API nebo stránka maxa.cz nevrátila data (HTTP chyba, změna formátu)."""


def na_prazsky_cas(raw: str) -> datetime | None:
    """Čas tahu z API → naivní pražský čas. Řetězec bez zóny se bere jako už pražský čas."""
    if not isinstance(raw, str) or "T" not in raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(PRAHA).replace(tzinfo=None)
    return dt.replace(microsecond=0)


def rozeber_odpoved(data: dict) -> list[VstupniTah]:
    """Jedna stránka odpovědi `draws/grouped` → tahy MAXA.

    `content` = dny `{date, draws: [{id, date, type, drawn: {numbers: [6 čísel]}}]}`, `date` tahu
    je v UTC („2026-12-19T13:00:00.000Z“), `type` je AFTERNOON / EVENING. Čas tahu (slot) se bere
    z `type`; bez něj podle hodiny (≥ 17 → večer) jako v původním skriptu. O svátcích bývá večerní
    tah už odpoledne (např. 24. 12. ve 15:00) — `type` je i tak EVENING. Klíč tahu je
    `YYYY-MM-DD|<slot>` jako v historii; kdyby pod jedním klíčem byly dva tahy, rozliší je `line`
    (2. má čas o minutu později, stejně jako import historie). `drawn_at` je oficiální čas tahu
    (14:10 / 18:10), skutečný čas z API je v `meta.cas_api`.
    """
    if not isinstance(data, dict) or not isinstance(data.get("content"), list):
        raise ChybaMaxa(f"Neočekávaný formát odpovědi API: {str(data)[:200]}")
    surove = []
    for den_zaznam in data["content"]:
        if not isinstance(den_zaznam, dict):
            continue
        den_text = str(den_zaznam.get("date", ""))[:10]
        for tah in den_zaznam.get("draws") or []:
            if not isinstance(tah, dict) or not isinstance(tah.get("drawn"), dict):
                continue
            cisla = tah["drawn"].get("numbers") or []
            if not cisla:
                continue  # ještě nevylosováno
            cas = na_prazsky_cas(tah.get("date"))
            den = cas.date() if cas else date.fromisoformat(den_text)
            slot = TYPY_TAHU.get(tah.get("type")) or ("vecer" if cas and cas.hour >= 17 else "odpoledne")
            surove.append((den, slot, cas or datetime.combine(den, MAXA_SLOT_TIMES[slot]), tah, cisla))
    surove.sort(key=lambda z: z[2])
    tahy: list[VstupniTah] = []
    radky: dict[str, int] = {}
    for den, slot, _cas, tah, cisla in surove:
        klic = f"{den.isoformat()}|{slot}"
        radky[klic] = radek = radky.get(klic, 0) + 1
        meta = {"zdroj": "maxa.cz", "cas_api": tah.get("date")}
        if tah.get("id") is not None:
            meta["id_tahu"] = tah["id"]
        tahy.append(VstupniTah(
            game="maxa", source_id=klic, line=radek,
            drawn_at=datetime.combine(den, MAXA_SLOT_TIMES[slot]) + timedelta(minutes=radek - 1),
            slot=slot, numbers={"main": [int(n) for n in cisla]}, meta=meta))
    return tahy


def url_api(od: date, do: date, stranka: int) -> str:
    return (f"{URL_API}?from={od.isoformat()}&to={do.isoformat()}&lotteryType=DAILY"
            f"&page={stranka}&size={VELIKOST_STRANKY}&sort=date%2Cdesc")


def stahni_blok(nacti_json, od: date, do: date) -> tuple[list[VstupniTah], int]:
    """Všechny stránky API pro rozsah dní → (tahy, počet dní podle API)."""
    tahy, stranka, stranek, celkem = [], 0, 1, 0
    while stranka < stranek:
        data = nacti_json(url_api(od, do, stranka))
        if stranka == 0:
            strankovani = (data.get("pagination") if isinstance(data, dict) else None) or {}
            stranek = int(strankovani.get("totalPages", 1) or 1)
            celkem = int(strankovani.get("totalElements", 0) or 0)
        tahy += rozeber_odpoved(data)
        stranka += 1
        if stranka < stranek:
            time.sleep(0.4)
    return tahy, celkem


class ProhlizecMaxa:
    """Headless Chromium s relací maxa.cz; `nacti_json(url)` volá API z kontextu stránky."""

    def __enter__(self):
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        volby = Options()
        for prepinac in PREPINACE_CHROMU:
            volby.add_argument(prepinac)
        volby.add_experimental_option("excludeSwitches", ["enable-logging"])
        if os.path.exists(CHROMIUM):
            volby.binary_location = CHROMIUM
        # Chromium potřebuje zapisovatelný HOME (profil, .pki); v podu je kořen jen pro čtení → /tmp.
        domov = os.environ.get("HOME", "")
        prostredi = None if domov and os.access(domov, os.W_OK) else {**os.environ, "HOME": tempfile.gettempdir()}
        cesta = CHROMEDRIVER if os.path.exists(CHROMEDRIVER) else None
        sluzba = Service(cesta, env=prostredi)
        self.driver = webdriver.Chrome(service=sluzba, options=volby)
        try:
            self.driver.set_script_timeout(60)
            self.driver.get(URL_STRANKY)
            time.sleep(5)
            log.info("MAXA: stránka načtena (%s)", self.driver.title)
            try:
                tlacitko = WebDriverWait(self.driver, 15).until(
                    EC.element_to_be_clickable((By.XPATH, TLACITKA_COOKIES)))
                self.driver.execute_script("arguments[0].click()", tlacitko)
                time.sleep(3)
            except Exception:  # noqa: BLE001  lišta cookies nemusí být (původní skript pokračuje také)
                log.info("MAXA: lišta cookies nenalezena")
        except BaseException:
            self.driver.quit()
            raise
        return self

    def __exit__(self, *exc):
        self.driver.quit()

    def nacti_json(self, url: str) -> dict:
        vysledek = self.driver.execute_async_script(FETCH_JS, url)
        if not isinstance(vysledek, dict) or not vysledek.get("ok"):
            chyba = vysledek.get("error") if isinstance(vysledek, dict) else vysledek
            raise ChybaMaxa(f"API maxa.cz vrátilo chybu {chyba} (stránka: {self.driver.title!r}) pro {url}")
        return vysledek["data"]


@registruj_zdroj
class ZdrojMaxa:
    """Tahy MAXA od `od` do dneška; při `od=None` celá historie po ročních blocích."""

    hra = "maxa"

    def __init__(self, prohlizec=ProhlizecMaxa, dnes=None):
        self.prohlizec = prohlizec  # pro testy: kontextový manažer s metodou nacti_json(url)
        self.dnes = dnes

    def stahni(self, od: datetime | None) -> list[VstupniTah]:
        dnes = self.dnes or datetime.now(PRAHA).date()
        do = dnes + timedelta(days=1)
        with self.prohlizec() as prohlizec:
            if od is not None:
                tahy, _ = stahni_blok(prohlizec.nacti_json, od.date(), do)
                return [t for t in tahy if t.drawn_at >= od]
            tahy, prazdnych = [], 0
            for rok in range(MAX_LET):
                konec = do - timedelta(days=rok * BLOK_DNU)
                blok, dni = stahni_blok(prohlizec.nacti_json, konec - timedelta(days=BLOK_DNU), konec)
                tahy += blok
                prazdnych = 0 if dni else prazdnych + 1
                if prazdnych >= PRAZDNYCH_BLOKU_NA_KONEC:
                    break
            return tahy
