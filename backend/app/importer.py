"""Pure parsers for manually uploaded draw files (CSV and JSON). No database access here.

CSV: header `drawn_at,slot,line,<pool names>` (or `date` + `time` instead of `drawn_at`).
     Delimiter `,`, `;` or tab. Pool cells hold numbers separated by spaces, `;` or `,` (quoted).
JSON: a list of `{drawn_at, slot?, line?, numbers: {pool: [...]}}` (optionally wrapped in
      `{"draws": [...]}`), or the historical MAXA export `{draws: [[...]], dates: [...], times: [...]}`.

Times are Europe/Prague local unless they carry an offset; they are stored as naive Prague local
time, the convention of the `draws` table (see models.Draw).
"""
import csv
import io
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.games import Game
from app.sources.types import DrawIn, validation_error

PRAGUE = ZoneInfo("Europe/Prague")
MAX_ERRORS = 50
# Official MAXA draw times; also used by the historical seed file, which has no times.
MAXA_SLOT_TIMES = {"odpoledne": time(14, 10), "vecer": time(18, 10)}
_NUM_SPLIT = re.compile(r"[\s,;]+")
_CZ_DATE = re.compile(r"^(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$")


class RowError(ValueError):
    """A problem with one input row; the message is shown to the administrator."""


@dataclass
class ParseResult:
    draws: list[DrawIn] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)  # first MAX_ERRORS of {row, message}
    error_count: int = 0
    parsed: int = 0  # data rows seen
    in_file_duplicates: int = 0

    def add_error(self, row: int, message: str) -> None:
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"row": row, "message": message})


# --- values -------------------------------------------------------------------------------------

def _to_local(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        dt = dt.astimezone(PRAGUE).replace(tzinfo=None)
    return dt.replace(microsecond=0)


def parse_date(raw: str) -> date:
    raw = raw.strip()
    m = _CZ_DATE.match(raw)
    if m and m.group(4) is None:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise RowError(f"Neplatné datum „{raw}“ (použijte RRRR-MM-DD nebo D.M.RRRR).") from None


def parse_time(raw: str) -> time:
    raw = raw.strip()
    try:
        return time.fromisoformat(raw if len(raw.split(":")[0]) == 2 else "0" + raw)
    except ValueError:
        raise RowError(f"Neplatný čas „{raw}“ (použijte HH:MM).") from None


def parse_datetime(raw: str) -> tuple[datetime, bool]:
    """Parse ISO or Czech `D.M.YYYY [HH:MM]`. Returns (Prague local naive datetime, has_time)."""
    raw = str(raw).strip()
    if not raw:
        raise RowError("Chybí datum tahu.")
    m = _CZ_DATE.match(raw)
    if m:
        try:
            day = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            if m.group(4) is None:
                return datetime.combine(day, time()), False
            return datetime.combine(day, time(int(m.group(4)), int(m.group(5)), int(m.group(6) or 0))), True
        except ValueError:
            raise RowError(f"Neplatné datum „{raw}“.") from None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise RowError(f"Neplatné datum „{raw}“ (použijte RRRR-MM-DD HH:MM nebo D.M.RRRR HH:MM).") from None
    return _to_local(dt), len(raw) > 10


def parse_numbers(raw) -> list[int]:
    if isinstance(raw, list):
        items = raw
    else:
        items = [t for t in _NUM_SPLIT.split(str(raw or "").strip()) if t]
    out = []
    for item in items:
        if isinstance(item, bool):
            raise RowError(f"Neplatné číslo „{item}“.")
        if isinstance(item, int):
            out.append(item)
            continue
        text = str(item).strip()
        if not re.fullmatch(r"\d{1,3}", text):
            raise RowError(f"Neplatné číslo „{text}“.")
        out.append(int(text))
    return out


def normalize_slot(raw) -> str | None:
    if raw is None:
        return None
    text = unicodedata.normalize("NFKD", str(raw)).encode("ascii", "ignore").decode().strip().lower()
    return text.replace(" ", "").replace(".", "") or None


def _parse_line(raw) -> int | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(str(raw).strip())
    except ValueError:
        raise RowError(f"Neplatný řádek (line) „{raw}“.") from None


# --- one record ---------------------------------------------------------------------------------

def manual_source_id(game: Game, drawn_at: datetime, slot: str | None) -> str:
    """Deterministic key, so uploading the same file twice stores nothing new.

    MAXA uses the `<day>|<slot>` key of the historical seed so manual uploads line up with it.
    """
    if game.slug == "maxa" and slot:
        return f"{drawn_at.date().isoformat()}|{slot}"
    return f"manual|{drawn_at.isoformat(timespec='minutes')}|{slot or ''}"


def build_draw(game: Game, *, drawn_at=None, day=None, at=None, slot=None, line=None, numbers=None,
               meta: dict | None = None) -> DrawIn:
    """Turn raw field values into a validated DrawIn. Raises RowError."""
    slot = normalize_slot(slot)
    if drawn_at not in (None, ""):
        when, has_time = parse_datetime(drawn_at)
    elif day not in (None, ""):
        when = datetime.combine(parse_date(str(day)), time())
        has_time = at not in (None, "")
        if has_time:
            when = datetime.combine(when.date(), parse_time(str(at)))
    else:
        raise RowError("Chybí datum tahu (sloupec drawn_at nebo date).")
    if game.slug == "maxa":
        if slot is None and has_time:
            slot = "vecer" if when.hour >= 17 else "odpoledne"
        if not has_time and slot in MAXA_SLOT_TIMES:
            when = datetime.combine(when.date(), MAXA_SLOT_TIMES[slot])
    if not isinstance(numbers, dict):
        raise RowError("Chybí čísla tahu.")
    parsed = {name: parse_numbers(value) for name, value in numbers.items()}
    item = DrawIn(game.slug, manual_source_id(game, when, slot), _parse_line(line) or 1, when, slot, parsed,
                  {"manual": True} if meta is None else meta)
    error = validation_error(game, item)
    if error:
        raise RowError(error)
    return item


def _collect(game: Game, result: ParseResult, rows) -> ParseResult:
    """rows: iterable of (row number, keyword arguments for build_draw)."""
    seen: dict[tuple[str, int], int] = {}
    next_line: dict[str, int] = {}
    for row_no, kwargs in rows:
        result.parsed += 1
        try:
            item = build_draw(game, **kwargs)
        except RowError as exc:
            result.add_error(row_no, str(exc))
            continue
        if kwargs.get("line") in (None, "") and game.slug == "maxa":
            # Holidays have two afternoon MAXA draws under one key: number them like the seed does.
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

def _delimiter(header: str) -> str:
    if "\t" in header:
        return "\t"
    return ";" if header.count(";") > header.count(",") else ","


def parse_csv(game: Game, text: str) -> ParseResult:
    result = ParseResult()
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=_delimiter(first))
    fields = [(f or "").strip().lower() for f in (reader.fieldnames or [])]
    reader.fieldnames = fields
    missing = [p.name for p in game.pools if p.name not in fields]
    if "drawn_at" not in fields and "date" not in fields:
        missing.insert(0, "drawn_at")
    if missing:
        result.add_error(1, f"V hlavičce chybí sloupce: {', '.join(missing)}. "
                            f"Očekáváno: drawn_at,slot,line,{','.join(p.name for p in game.pools)}.")
        return result

    def rows():
        for row in reader:
            if not any((v or "").strip() for k, v in row.items() if k is not None):
                continue  # blank line
            yield reader.line_num, {
                "drawn_at": row.get("drawn_at"), "day": row.get("date"), "at": row.get("time"),
                "slot": row.get("slot") or None, "line": row.get("line"),
                "numbers": {p.name: row.get(p.name) for p in game.pools},
            }

    try:
        return _collect(game, result, rows())
    except csv.Error as exc:
        result.add_error(reader.line_num, f"Chybný formát CSV: {exc}")
        return result


# --- JSON ---------------------------------------------------------------------------------------

def _maxa_seed_rows(data: dict):
    for i, (nums, day, slot) in enumerate(zip(data["draws"], data["dates"], data["times"], strict=False)):
        yield i + 1, {"day": day, "slot": slot, "numbers": {"main": nums}, "meta": {}}


def _record_rows(game: Game, records: list):
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            yield i + 1, {"numbers": None}
            continue
        numbers = rec.get("numbers")
        if isinstance(numbers, list) and len(game.pools) == 1:
            numbers = {game.main.name: numbers}
        yield i + 1, {"drawn_at": rec.get("drawn_at"), "day": rec.get("date"), "at": rec.get("time"),
                      "slot": rec.get("slot"), "line": rec.get("line"), "numbers": numbers}


def parse_json(game: Game, data) -> ParseResult:
    result = ParseResult()
    if isinstance(data, dict) and isinstance(data.get("dates"), list) and isinstance(data.get("draws"), list):
        if game.slug != "maxa":
            result.add_error(0, "Soubor ve formátu historie MAXA lze nahrát jen ke hře Maxa.")
            return result
        return _collect(game, result, _maxa_seed_rows(data))
    if isinstance(data, dict) and isinstance(data.get("draws"), list):
        data = data["draws"]
    if not isinstance(data, list):
        result.add_error(0, "JSON musí být seznam tahů nebo objekt s klíčem „draws“.")
        return result
    return _collect(game, result, _record_rows(game, data))


# --- entry point --------------------------------------------------------------------------------

def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1250")  # Czech Excel exports


def parse_file(game: Game, raw: bytes, filename: str = "") -> ParseResult:
    """Detect the format by extension or content and parse it."""
    text = decode(raw)
    name = filename.lower()
    is_json = name.endswith(".json") or (not name.endswith(".csv") and text.lstrip()[:1] in ("[", "{"))
    if not is_json:
        return parse_csv(game, text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        result = ParseResult()
        result.add_error(exc.lineno, f"Neplatný JSON: {exc.msg}")
        return result
    return parse_json(game, data)


def csv_template(game: Game) -> str:
    """Header plus one example row for the given game."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["drawn_at", "slot", "line", *(p.name for p in game.pools)])
    when = "2025-01-15 18:10" if game.slug == "maxa" else "2025-01-15 20:00"
    writer.writerow([when, game.slots[-1] if game.slots else "", 1,
                     *(" ".join(str(n) for n in range(1, p.drawn + 1)) for p in game.pools)])
    return out.getvalue()
