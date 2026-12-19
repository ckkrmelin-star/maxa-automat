"""Čisté parsery ručně nahraných souborů s tahy (CSV a JSON). Žádný přístup k databázi.

CSV: hlavička `drawn_at,slot,line,<názvy osudí>` (nebo `date` + `time` místo `drawn_at`).
     Oddělovač `,`, `;` nebo tabulátor. Buňky osudí obsahují čísla oddělená mezerou, `;` nebo `,`
     (v uvozovkách).
JSON: seznam `{drawn_at, slot?, line?, numbers: {osudí: [...]}}` (případně zabalený do
      `{"draws": [...]}`), nebo historický export MAXA `{draws: [[...]], dates: [...], times: [...]}`.

Časy jsou místní Europe/Prague, pokud nenesou posun; ukládají se jako naivní pražský místní čas,
což je konvence tabulky `draws` (viz models.Draw).
"""
import csv
import io
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.games import Hra
from app.sources.types import VstupniTah, chyba_validace

PRAGUE = ZoneInfo("Europe/Prague")
MAX_ERRORS = 50
# Oficiální časy tahů MAXA; používá je i historický soubor, který časy nemá.
MAXA_SLOT_TIMES = {"odpoledne": time(14, 10), "vecer": time(18, 10)}
_NUM_SPLIT = re.compile(r"[\s,;]+")
_CZ_DATE = re.compile(r"^(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$")


class ChybaRadku(ValueError):
    """Problém s jedním vstupním řádkem; zprávu uvidí správce."""


@dataclass
class VysledekRozboru:
    """Výsledek rozboru souboru: platné tahy, chyby a počítadla."""

    draws: list[VstupniTah] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)  # prvních MAX_ERRORS záznamů {row, message}
    error_count: int = 0
    parsed: int = 0  # počet přečtených datových řádků
    in_file_duplicates: int = 0

    def pridej_chybu(self, row: int, message: str) -> None:
        """Započítá chybu; uloží jen prvních MAX_ERRORS zpráv."""
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"row": row, "message": message})


# --- hodnoty -----------------------------------------------------------------------------------

def _na_mistni_cas(dt: datetime) -> datetime:
    """Převede čas s posunem na naivní pražský místní čas a zahodí mikrosekundy."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(PRAGUE).replace(tzinfo=None)
    return dt.replace(microsecond=0)


def rozeber_datum(raw: str) -> date:
    """Datum ve tvaru RRRR-MM-DD nebo D.M.RRRR."""
    raw = raw.strip()
    m = _CZ_DATE.match(raw)
    if m and m.group(4) is None:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ChybaRadku(f"Neplatné datum „{raw}“ (použijte RRRR-MM-DD nebo D.M.RRRR).") from None


def rozeber_cas(raw: str) -> time:
    """Čas ve tvaru HH:MM (i H:MM)."""
    raw = raw.strip()
    try:
        return time.fromisoformat(raw if len(raw.split(":")[0]) == 2 else "0" + raw)
    except ValueError:
        raise ChybaRadku(f"Neplatný čas „{raw}“ (použijte HH:MM).") from None


def rozeber_datum_a_cas(raw: str) -> tuple[datetime, bool]:
    """Rozebere ISO nebo český tvar `D.M.RRRR [HH:MM]`. Vrací (naivní pražský čas, zda obsahoval čas)."""
    raw = str(raw).strip()
    if not raw:
        raise ChybaRadku("Chybí datum tahu.")
    m = _CZ_DATE.match(raw)
    if m:
        try:
            day = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            if m.group(4) is None:
                return datetime.combine(day, time()), False
            return datetime.combine(day, time(int(m.group(4)), int(m.group(5)), int(m.group(6) or 0))), True
        except ValueError:
            raise ChybaRadku(f"Neplatné datum „{raw}“.") from None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise ChybaRadku(f"Neplatné datum „{raw}“ (použijte RRRR-MM-DD HH:MM nebo D.M.RRRR HH:MM).") from None
    return _na_mistni_cas(dt), len(raw) > 10


def rozeber_cisla(raw) -> list[int]:
    """Čísla ze seznamu nebo z textu odděleného mezerami, čárkami či středníky."""
    if isinstance(raw, list):
        items = raw
    else:
        items = [t for t in _NUM_SPLIT.split(str(raw or "").strip()) if t]
    out = []
    for item in items:
        if isinstance(item, bool):
            raise ChybaRadku(f"Neplatné číslo „{item}“.")
        if isinstance(item, int):
            out.append(item)
            continue
        text = str(item).strip()
        if not re.fullmatch(r"\d{1,3}", text):
            raise ChybaRadku(f"Neplatné číslo „{text}“.")
        out.append(int(text))
    return out


def normalizuj_cas_tahu(raw) -> str | None:
    """Čas tahu bez diakritiky, mezer a teček, malými písmeny („Večer“ -> „vecer“)."""
    if raw is None:
        return None
    text = unicodedata.normalize("NFKD", str(raw)).encode("ascii", "ignore").decode().strip().lower()
    return text.replace(" ", "").replace(".", "") or None


def _rozeber_radek_tahu(raw) -> int | None:
    """Číslo řádku tahu (sloupec line), nebo None, když chybí."""
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(str(raw).strip())
    except ValueError:
        raise ChybaRadku(f"Neplatný řádek (line) „{raw}“.") from None


# --- jeden záznam ------------------------------------------------------------------------------

def rucni_zdrojovy_klic(game: Hra, drawn_at: datetime, slot: str | None) -> str:
    """Deterministický klíč, aby opakované nahrání stejného souboru nic nového neuložilo.

    MAXA používá klíč `<den>|<čas tahu>` z historického souboru, aby ruční nahrávky seděly s ním.
    """
    if game.slug == "maxa" and slot:
        return f"{drawn_at.date().isoformat()}|{slot}"
    return f"manual|{drawn_at.isoformat(timespec='minutes')}|{slot or ''}"


def sestav_tah(game: Hra, *, drawn_at=None, day=None, at=None, slot=None, line=None, numbers=None,
               meta: dict | None = None) -> VstupniTah:
    """Z hodnot polí sestaví zkontrolovaný VstupniTah. Při chybě vyhodí ChybaRadku."""
    slot = normalizuj_cas_tahu(slot)
    if drawn_at not in (None, ""):
        when, has_time = rozeber_datum_a_cas(drawn_at)
    elif day not in (None, ""):
        when = datetime.combine(rozeber_datum(str(day)), time())
        has_time = at not in (None, "")
        if has_time:
            when = datetime.combine(when.date(), rozeber_cas(str(at)))
    else:
        raise ChybaRadku("Chybí datum tahu (sloupec drawn_at nebo date).")
    if game.slug == "maxa":
        if slot is None and has_time:
            slot = "vecer" if when.hour >= 17 else "odpoledne"
        if not has_time and slot in MAXA_SLOT_TIMES:
            when = datetime.combine(when.date(), MAXA_SLOT_TIMES[slot])
    if not isinstance(numbers, dict):
        raise ChybaRadku("Chybí čísla tahu.")
    parsed = {name: rozeber_cisla(value) for name, value in numbers.items()}
    item = VstupniTah(game.slug, rucni_zdrojovy_klic(game, when, slot), _rozeber_radek_tahu(line) or 1, when, slot,
                      parsed, {"manual": True} if meta is None else meta)
    error = chyba_validace(game, item)
    if error:
        raise ChybaRadku(error)
    return item


def _posbirej(game: Hra, result: VysledekRozboru, rows) -> VysledekRozboru:
    """rows: posloupnost dvojic (číslo řádku, pojmenované argumenty pro sestav_tah)."""
    seen: dict[tuple[str, int], int] = {}
    next_line: dict[str, int] = {}
    for row_no, kwargs in rows:
        result.parsed += 1
        try:
            item = sestav_tah(game, **kwargs)
        except ChybaRadku as exc:
            result.pridej_chybu(row_no, str(exc))
            continue
        if kwargs.get("line") in (None, "") and game.slug == "maxa":
            # O svátcích jsou pod jedním klíčem dva odpolední tahy MAXA: očíslujeme je stejně jako historie.
            next_line[item.source_id] = item.line = next_line.get(item.source_id, 0) + 1
            if item.line > 1:
                item.drawn_at += timedelta(minutes=item.line - 1)
        key = (item.source_id, item.line)
        if key in seen:
            result.in_file_duplicates += 1
            continue
        seen[key] = row_no
        result.draws.append(item)
    return result


# --- CSV ----------------------------------------------------------------------------------------

def _oddelovac(header: str) -> str:
    """Odhadne oddělovač CSV z hlavičky (tabulátor, středník, nebo čárka)."""
    if "\t" in header:
        return "\t"
    return ";" if header.count(";") > header.count(",") else ","


def rozeber_csv(game: Hra, text: str) -> VysledekRozboru:
    """Rozebere CSV s hlavičkou; chybějící sloupce nahlásí jako chybu řádku 1."""
    result = VysledekRozboru()
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=_oddelovac(first))
    fields = [(f or "").strip().lower() for f in (reader.fieldnames or [])]
    reader.fieldnames = fields
    missing = [p.name for p in game.pools if p.name not in fields]
    if "drawn_at" not in fields and "date" not in fields:
        missing.insert(0, "drawn_at")
    if missing:
        result.pridej_chybu(1, f"V hlavičce chybí sloupce: {', '.join(missing)}. "
                            f"Očekáváno: drawn_at,slot,line,{','.join(p.name for p in game.pools)}.")
        return result

    def radky():
        """Neprázdné řádky CSV jako argumenty pro sestav_tah."""
        for row in reader:
            if not any((v or "").strip() for k, v in row.items() if k is not None):
                continue  # prázdný řádek
            yield reader.line_num, {
                "drawn_at": row.get("drawn_at"), "day": row.get("date"), "at": row.get("time"),
                "slot": row.get("slot") or None, "line": row.get("line"),
                "numbers": {p.name: row.get(p.name) for p in game.pools},
            }

    try:
        return _posbirej(game, result, radky())
    except csv.Error as exc:
        result.pridej_chybu(reader.line_num, f"Chybný formát CSV: {exc}")
        return result


# --- JSON ---------------------------------------------------------------------------------------

def _radky_historie_maxa(data: dict):
    """Řádky historického exportu MAXA (paralelní seznamy draws, dates, times).

    O svátcích (24.–26. 12., 31. 12., 1. 1.) bývá večerní tah už odpoledne a export ho podle hodiny
    označil „odpoledne“. Den se dvěma tahy „odpoledne“ a bez večerního má první z nich večerní
    (export je řazený od novějšího tahu; ověřeno proti API maxa.cz pro všech 55 takových dní,
    viz migrace 0004), druhý je skutečný odpolední.
    """
    rows = list(zip(data["draws"], data["dates"], data["times"], strict=False))
    sloty_dne: dict[str, list[str | None]] = {}
    for _nums, day, slot in rows:
        sloty_dne.setdefault(str(day), []).append(normalizuj_cas_tahu(slot))
    prvni_svatecni = {day for day, sloty in sloty_dne.items() if sloty == ["odpoledne", "odpoledne"]}
    for i, (nums, day, slot) in enumerate(rows):
        if str(day) in prvni_svatecni:
            prvni_svatecni.discard(str(day))
            slot = "vecer"
        yield i + 1, {"day": day, "slot": slot, "numbers": {"main": nums}, "meta": {}}


def _radky_zaznamu(game: Hra, records: list):
    """Řádky ze seznamu JSON záznamů; u hry s jedním osudím stačí seznam čísel."""
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            yield i + 1, {"numbers": None}
            continue
        numbers = rec.get("numbers")
        if isinstance(numbers, list) and len(game.pools) == 1:
            numbers = {game.hlavni_osudi.name: numbers}
        yield i + 1, {"drawn_at": rec.get("drawn_at"), "day": rec.get("date"), "at": rec.get("time"),
                      "slot": rec.get("slot"), "line": rec.get("line"), "numbers": numbers}


def rozeber_json(game: Hra, data) -> VysledekRozboru:
    """Rozebere JSON: seznam záznamů, objekt s klíčem draws, nebo historii MAXA."""
    result = VysledekRozboru()
    if isinstance(data, dict) and isinstance(data.get("dates"), list) and isinstance(data.get("draws"), list):
        if game.slug != "maxa":
            result.pridej_chybu(0, "Soubor ve formátu historie MAXA lze nahrát jen ke hře Maxa.")
            return result
        return _posbirej(game, result, _radky_historie_maxa(data))
    if isinstance(data, dict) and isinstance(data.get("draws"), list):
        data = data["draws"]
    if not isinstance(data, list):
        result.pridej_chybu(0, "JSON musí být seznam tahů nebo objekt s klíčem „draws“.")
        return result
    return _posbirej(game, result, _radky_zaznamu(game, data))


# --- vstupní bod -------------------------------------------------------------------------------

def dekoduj(raw: bytes) -> str:
    """UTF-8 (i s BOM), jinak cp1250."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1250")  # exporty z českého Excelu


def rozeber_soubor(game: Hra, raw: bytes, filename: str = "") -> VysledekRozboru:
    """Rozpozná formát podle přípony nebo obsahu a soubor rozebere."""
    text = dekoduj(raw)
    name = filename.lower()
    is_json = name.endswith(".json") or (not name.endswith(".csv") and text.lstrip()[:1] in ("[", "{"))
    if not is_json:
        return rozeber_csv(game, text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result = VysledekRozboru()
        result.pridej_chybu(exc.lineno, f"Neplatný JSON: {exc.msg}")
        return result
    return rozeber_json(game, data)


def sablona_csv(game: Hra) -> str:
    """Hlavička a jeden ukázkový řádek pro danou hru."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["drawn_at", "slot", "line", *(p.name for p in game.pools)])
    when = "2025-01-15 18:10" if game.slug == "maxa" else "2025-01-15 20:00"
    writer.writerow([when, game.slots[-1] if game.slots else "", 1,
                     *(" ".join(str(n) for n in range(1, p.drawn + 1)) for p in game.pools)])
    return out.getvalue()
