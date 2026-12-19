import json
from datetime import datetime

from app.games import najdi_hru
from app.importer import rozeber_csv, rozeber_json, rozeber_soubor, sablona_csv
from app.ingest import importuj_historii_maxa, importuj_soubor, uloz_tahy
from app.sources.types import VstupniTah, chyba_validace, je_platny

EJ = najdi_hru("eurojackpot")
MAXA = najdi_hru("maxa")
SPORTKA = najdi_hru("sportka")


def test_csv_zakladni_iso_a_mezery():
    res = rozeber_csv(EJ, "drawn_at,slot,line,main,euro\n2015-03-06T20:00,,1,1 2 3 4 5,1 2\n")
    assert res.error_count == 0 and res.parsed == 1
    d = res.draws[0]
    assert d.drawn_at == datetime(2015, 3, 6, 20, 0) and d.slot is None and d.line == 1
    assert d.numbers == {"main": [1, 2, 3, 4, 5], "euro": [1, 2]}
    assert d.source_id == "manual|2015-03-06T20:00|"


def test_csv_stredniky_ceska_data_a_sloupce_datum_cas():
    text = "date;time;slot;main;euro\n6.3.2015;20:00;;1,2,3,4,5;1,2\n13. 3. 2015;9:05;;\"5 6 7 8 9\";3;4\n"
    res = rozeber_csv(EJ, text)
    # druhý řádek má `3;4` rozdělené do dvou buněk -> euro dostane jen "3" -> chyba
    assert [d.drawn_at for d in res.draws] == [datetime(2015, 3, 6, 20, 0)]
    assert res.error_count == 1 and res.errors[0]["row"] == 3


def test_csv_carky_v_uvozovkach_a_cesky_datum_a_cas():
    text = 'drawn_at,slot,main\n"1.5.2024 18:10",vecer,"1, 2, 3, 4, 5, 6"\n'
    res = rozeber_csv(MAXA, text)
    assert res.error_count == 0
    d = res.draws[0]
    assert d.drawn_at == datetime(2024, 5, 1, 18, 10) and d.slot == "vecer"
    assert d.source_id == "2024-05-01|vecer"  # stejný klíč jako historie MAXA


def test_csv_maxa_cas_tahu_z_casu_a_vychozi_cas_z_casu_tahu():
    text = "drawn_at,slot,main\n2024-05-01 14:00,,1 2 3 4 5 6\n2024-05-02,Večer,1 2 3 4 5 7\n"
    res = rozeber_csv(MAXA, text)
    assert res.error_count == 0
    assert [(d.slot, d.drawn_at) for d in res.draws] == [
        ("odpoledne", datetime(2024, 5, 1, 14, 0)), ("vecer", datetime(2024, 5, 2, 18, 10))]


def test_csv_posun_se_prevede_na_prazsky_cas():
    res = rozeber_csv(EJ, "drawn_at,main,euro\n2024-07-05T18:00:00Z,1 2 3 4 5,1 2\n")
    assert res.draws[0].drawn_at == datetime(2024, 7, 5, 20, 0)


def test_csv_neplatne_radky_se_hlasi():
    text = ("drawn_at,slot,line,main\n"
            "2024-01-01,tah1,1,1 2 3 4 5\n"  # 5 čísel
            "2024-01-02,tah1,1,1 2 3 4 5 50\n"  # mimo rozsah
            "2024-01-03,tah1,1,1 1 2 3 4 5\n"  # opakované
            "2024-01-04,tah3,1,1 2 3 4 5 6\n"  # neznámý čas tahu
            "2024-13-01,tah1,1,1 2 3 4 5 6\n"  # chybné datum
            "2024-01-05,tah1,1,1 2 x 4 5 6\n"  # chybné číslo
            "2024-01-06,tah1,1,1 2 3 4 5 6\n")
    res = rozeber_csv(SPORTKA, text)
    assert res.parsed == 7 and len(res.draws) == 1 and res.error_count == 6
    assert [e["row"] for e in res.errors] == [2, 3, 4, 5, 6, 7]
    assert "očekáváno 6" in res.errors[0]["message"]
    assert "1–49" in res.errors[1]["message"]


def test_csv_chybejici_sloupce():
    res = rozeber_csv(EJ, "drawn_at,main\n2024-01-01,1 2 3 4 5\n")
    assert res.error_count == 1 and "euro" in res.errors[0]["message"] and not res.draws


def test_csv_duplicity_v_souboru_se_pocitaji():
    text = "drawn_at,main,euro\n2024-01-01 20:00,1 2 3 4 5,1 2\n2024-01-01 20:00,1 2 3 4 5,1 2\n"
    res = rozeber_csv(EJ, text)
    assert len(res.draws) == 1 and res.in_file_duplicates == 1


def test_json_zaznamy_a_seznam_pro_jedno_osudi():
    data = [{"drawn_at": "2024-01-01T20:00", "numbers": {"main": [1, 2, 3, 4, 5], "euro": [3, 4]}},
            {"date": "2024-01-08", "time": "20:00", "numbers": {"main": [1, 2, 3, 4, 5]}}]
    res = rozeber_json(EJ, data)
    assert len(res.draws) == 1 and res.errors[0]["row"] == 2
    res = rozeber_json(najdi_hru("keno"), {"draws": [{"drawn_at": "2024-01-01 10:05", "numbers": list(range(1, 13))}]})
    assert res.error_count == 0 and res.draws[0].numbers == {"main": list(range(1, 13))}


def test_json_format_historie_maxa_jen_pro_maxu():
    seed = {"draws": [[1, 2, 3, 4, 5, 6]], "dates": ["2020-01-01"], "times": ["vecer"]}
    assert rozeber_json(MAXA, seed).draws[0].drawn_at == datetime(2020, 1, 1, 18, 10)
    assert rozeber_json(EJ, seed).error_count == 1


def test_rozbor_souboru_pozna_format_a_cp1250():
    raw = "drawn_at,slot,main\n2024-05-01,Večer,1 2 3 4 5 6\n".encode("cp1250")
    assert rozeber_soubor(MAXA, raw, "data.txt").draws[0].slot == "vecer"
    raw = json.dumps([{"drawn_at": "2024-05-01 18:10", "numbers": [1, 2, 3, 4, 5, 6]}]).encode()
    assert len(rozeber_soubor(MAXA, raw, "upload").draws) == 1
    assert rozeber_soubor(MAXA, b"[1,", "x.json").error_count == 1


def test_sablona_projde_tam_a_zpet():
    from app.games import GAMES

    for game in GAMES.values():
        res = rozeber_csv(game, sablona_csv(game))
        assert res.error_count == 0 and len(res.draws) == 1, (game.slug, res.errors)


def test_zpravy_validace():
    d = VstupniTah("eurojackpot", "x", 1, datetime(2024, 1, 1), None, {"main": [1, 2, 3, 4, 5], "euro": [1, 13]})
    assert "1–12" in chyba_validace(EJ, d)
    d.numbers["euro"] = [1, 2]
    assert je_platny(EJ, d)
    d.slot = "vecer"
    assert not je_platny(EJ, d)  # hra nemá časy tahů


def test_import_souboru_je_idempotentni(relace_db, tmp_path):
    path = tmp_path / "ej.csv"
    path.write_text("drawn_at,slot,line,main,euro\n2015-03-06T20:00,,1,1 2 3 4 5,1 2\n"
                    "2015-03-13T20:00,,1,6 7 8 9 10,3 4\n")
    dry = importuj_soubor(relace_db, EJ, path, dry_run=True)
    assert (dry.parsed, dry.valid, dry.inserted, dry.duplicates) == (2, 2, 0, 0)
    first = importuj_soubor(relace_db, EJ, path)
    assert first.inserted == 2
    again = importuj_soubor(relace_db, EJ, path)
    assert (again.inserted, again.duplicates) == (0, 2)


def test_existujici_tah_pod_jinym_zdrojovym_klicem_je_duplicita(relace_db, tmp_path):
    uloz_tahy(relace_db, [VstupniTah("eurojackpot", "12345", 1, datetime(2015, 3, 6, 20, 0), None,
                                     {"main": [1, 2, 3, 4, 5], "euro": [1, 2]})])
    path = tmp_path / "ej.csv"
    path.write_text("drawn_at,main,euro\n2015-03-06 20:00,1 2 3 4 5,1 2\n")
    report = importuj_soubor(relace_db, EJ, path)
    assert (report.inserted, report.duplicates) == (0, 1)


def test_import_historie_maxa_a_dvojite_svatecni_tahy(relace_db, tmp_path):
    seed = tmp_path / "maxa.json"
    seed.write_text(json.dumps({"draws": [[1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 12], [1, 3, 5, 7, 9, 11]],
                                "dates": ["2013-12-24"] * 3, "times": ["odpoledne", "odpoledne", "vecer"]}))
    assert importuj_historii_maxa(relace_db, seed) == 3
    assert importuj_historii_maxa(relace_db, seed) == 0
    # Tentýž večerní tah zadaný ručně se pozná jako už uložený.
    csv_path = tmp_path / "maxa.csv"
    csv_path.write_text("drawn_at,slot,main\n24.12.2013 18:00,vecer,1 3 5 7 9 11\n")
    report = importuj_soubor(relace_db, MAXA, csv_path)
    assert (report.inserted, report.duplicates) == (0, 1)
