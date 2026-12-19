import json
from datetime import datetime

from app.games import get_game
from app.importer import csv_template, parse_csv, parse_file, parse_json
from app.ingest import import_file, import_maxa_json, store_draws
from app.sources.types import DrawIn, is_valid, validation_error

EJ = get_game("eurojackpot")
MAXA = get_game("maxa")
SPORTKA = get_game("sportka")


def test_csv_basic_iso_and_space_separated():
    res = parse_csv(EJ, "drawn_at,slot,line,main,euro\n2015-03-06T20:00,,1,1 2 3 4 5,1 2\n")
    assert res.error_count == 0 and res.parsed == 1
    d = res.draws[0]
    assert d.drawn_at == datetime(2015, 3, 6, 20, 0) and d.slot is None and d.line == 1
    assert d.numbers == {"main": [1, 2, 3, 4, 5], "euro": [1, 2]}
    assert d.source_id == "manual|2015-03-06T20:00|"


def test_csv_semicolon_czech_dates_and_date_time_columns():
    text = "date;time;slot;main;euro\n6.3.2015;20:00;;1,2,3,4,5;1,2\n13. 3. 2015;9:05;;\"5 6 7 8 9\";3;4\n"
    res = parse_csv(EJ, text)
    # the second row has `3;4` split into two cells -> euro gets only "3" -> error
    assert [d.drawn_at for d in res.draws] == [datetime(2015, 3, 6, 20, 0)]
    assert res.error_count == 1 and res.errors[0]["row"] == 3


def test_csv_quoted_commas_and_czech_datetime():
    text = 'drawn_at,slot,main\n"1.5.2024 18:10",vecer,"1, 2, 3, 4, 5, 6"\n'
    res = parse_csv(MAXA, text)
    assert res.error_count == 0
    d = res.draws[0]
    assert d.drawn_at == datetime(2024, 5, 1, 18, 10) and d.slot == "vecer"
    assert d.source_id == "2024-05-01|vecer"  # shared with the MAXA seed


def test_csv_maxa_slot_from_time_and_default_time_from_slot():
    text = "drawn_at,slot,main\n2024-05-01 14:00,,1 2 3 4 5 6\n2024-05-02,Večer,1 2 3 4 5 7\n"
    res = parse_csv(MAXA, text)
    assert res.error_count == 0
    assert [(d.slot, d.drawn_at) for d in res.draws] == [
        ("odpoledne", datetime(2024, 5, 1, 14, 0)), ("vecer", datetime(2024, 5, 2, 18, 10))]


def test_csv_offset_is_converted_to_prague_local():
    res = parse_csv(EJ, "drawn_at,main,euro\n2024-07-05T18:00:00Z,1 2 3 4 5,1 2\n")
    assert res.draws[0].drawn_at == datetime(2024, 7, 5, 20, 0)


def test_csv_invalid_rows_are_reported():
    text = ("drawn_at,slot,line,main\n"
            "2024-01-01,tah1,1,1 2 3 4 5\n"  # 5 numbers
            "2024-01-02,tah1,1,1 2 3 4 5 50\n"  # out of range
            "2024-01-03,tah1,1,1 1 2 3 4 5\n"  # repeated
            "2024-01-04,tah3,1,1 2 3 4 5 6\n"  # unknown slot
            "2024-13-01,tah1,1,1 2 3 4 5 6\n"  # bad date
            "2024-01-05,tah1,1,1 2 x 4 5 6\n"  # bad number
            "2024-01-06,tah1,1,1 2 3 4 5 6\n")
    res = parse_csv(SPORTKA, text)
    assert res.parsed == 7 and len(res.draws) == 1 and res.error_count == 6
    assert [e["row"] for e in res.errors] == [2, 3, 4, 5, 6, 7]
    assert "očekáváno 6" in res.errors[0]["message"]
    assert "1–49" in res.errors[1]["message"]


def test_csv_missing_columns():
    res = parse_csv(EJ, "drawn_at,main\n2024-01-01,1 2 3 4 5\n")
    assert res.error_count == 1 and "euro" in res.errors[0]["message"] and not res.draws


def test_csv_in_file_duplicates_are_counted():
    text = "drawn_at,main,euro\n2024-01-01 20:00,1 2 3 4 5,1 2\n2024-01-01 20:00,1 2 3 4 5,1 2\n"
    res = parse_csv(EJ, text)
    assert len(res.draws) == 1 and res.in_file_duplicates == 1


def test_json_records_and_single_pool_list():
    data = [{"drawn_at": "2024-01-01T20:00", "numbers": {"main": [1, 2, 3, 4, 5], "euro": [3, 4]}},
            {"date": "2024-01-08", "time": "20:00", "numbers": {"main": [1, 2, 3, 4, 5]}}]
    res = parse_json(EJ, data)
    assert len(res.draws) == 1 and res.errors[0]["row"] == 2
    res = parse_json(get_game("keno"), {"draws": [{"drawn_at": "2024-01-01 10:05", "numbers": list(range(1, 13))}]})
    assert res.error_count == 0 and res.draws[0].numbers == {"main": list(range(1, 13))}


def test_json_maxa_seed_format_only_for_maxa():
    seed = {"draws": [[1, 2, 3, 4, 5, 6]], "dates": ["2020-01-01"], "times": ["vecer"]}
    assert parse_json(MAXA, seed).draws[0].drawn_at == datetime(2020, 1, 1, 18, 10)
    assert parse_json(EJ, seed).error_count == 1


def test_parse_file_detects_format_and_cp1250():
    raw = "drawn_at,slot,main\n2024-05-01,Večer,1 2 3 4 5 6\n".encode("cp1250")
    assert parse_file(MAXA, raw, "data.txt").draws[0].slot == "vecer"
    raw = json.dumps([{"drawn_at": "2024-05-01 18:10", "numbers": [1, 2, 3, 4, 5, 6]}]).encode()
    assert len(parse_file(MAXA, raw, "upload").draws) == 1
    assert parse_file(MAXA, b"[1,", "x.json").error_count == 1


def test_template_round_trips():
    from app.games import GAMES

    for game in GAMES.values():
        res = parse_csv(game, csv_template(game))
        assert res.error_count == 0 and len(res.draws) == 1, (game.slug, res.errors)


def test_validation_messages():
    d = DrawIn("eurojackpot", "x", 1, datetime(2024, 1, 1), None, {"main": [1, 2, 3, 4, 5], "euro": [1, 13]})
    assert "1–12" in validation_error(EJ, d)
    d.numbers["euro"] = [1, 2]
    assert is_valid(EJ, d)
    d.slot = "vecer"
    assert not is_valid(EJ, d)  # the game has no slots


def test_import_file_is_idempotent(session, tmp_path):
    path = tmp_path / "ej.csv"
    path.write_text("drawn_at,slot,line,main,euro\n2015-03-06T20:00,,1,1 2 3 4 5,1 2\n"
                    "2015-03-13T20:00,,1,6 7 8 9 10,3 4\n")
    dry = import_file(session, EJ, path, dry_run=True)
    assert (dry.parsed, dry.valid, dry.inserted, dry.duplicates) == (2, 2, 0, 0)
    first = import_file(session, EJ, path)
    assert first.inserted == 2
    again = import_file(session, EJ, path)
    assert (again.inserted, again.duplicates) == (0, 2)


def test_existing_draw_under_other_source_id_is_a_duplicate(session, tmp_path):
    store_draws(session, [DrawIn("eurojackpot", "12345", 1, datetime(2015, 3, 6, 20, 0), None,
                                 {"main": [1, 2, 3, 4, 5], "euro": [1, 2]})])
    path = tmp_path / "ej.csv"
    path.write_text("drawn_at,main,euro\n2015-03-06 20:00,1 2 3 4 5,1 2\n")
    report = import_file(session, EJ, path)
    assert (report.inserted, report.duplicates) == (0, 1)


def test_import_maxa_json_and_holiday_double_draws(session, tmp_path):
    seed = tmp_path / "maxa.json"
    seed.write_text(json.dumps({"draws": [[1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 12], [1, 3, 5, 7, 9, 11]],
                                "dates": ["2013-12-24"] * 3, "times": ["odpoledne", "odpoledne", "vecer"]}))
    assert import_maxa_json(session, seed) == 3
    assert import_maxa_json(session, seed) == 0
    # The same evening draw typed by hand is recognised as already stored.
    csv_path = tmp_path / "maxa.csv"
    csv_path.write_text("drawn_at,slot,main\n24.12.2013 18:00,vecer,1 3 5 7 9 11\n")
    report = import_file(session, MAXA, csv_path)
    assert (report.inserted, report.duplicates) == (0, 1)
