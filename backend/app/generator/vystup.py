"""Sestavení rozpisu pro API (sázky, cena, historie skupin) a jeho export do CSV."""
import csv
import io

from sqlalchemy.orm import Session

from app.games import Hra
from app.generator import NADPIS, UPOZORNENI
from app.generator.ceny_sazek import dopln_ceny
from app.generator.historie import dopln_historii, nacti_historii
from app.generator.rozpis import NastaveniRozpisu, rozepis
from app.generator.typy_sazek import REZIMY

UPOZORNENI_18 = "Určeno osobám starším 18 let. Loterie nemá paměť; každý tah je nezávislý."


def sestav_rozpis(db: Session, hra: Hra, cisla: dict[str, list[int]], nast: NastaveniRozpisu) -> dict:
    """Rozpis s cenou (je-li nastavená) a historií „všechna čísla společně“ každé sázky."""
    sazky = rozepis(hra, cisla, nast)
    cena = dopln_ceny(db, hra.slug, nast.typ.klic, sazky)
    historie = dopln_historii(hra, nacti_historii(db, hra), sazky)
    for i, s in enumerate(sazky, start=1):
        s["poradi"] = i
    return {"hra": hra.slug, "typ": nast.typ.data(), "rezim": {"klic": nast.rezim, "nazev": REZIMY[nast.rezim]},
            "nastaveni": nast.data(), "cisla": cisla, "pocet_sazek": len(sazky), "cena_celkem": cena,
            "historie": historie, "sazky": sazky, "upozorneni": UPOZORNENI}


def _cislo(x: float | None, digits: int = 2) -> str:
    return "" if x is None else f"{x:.{digits}f}".replace(".", ",")


def rozpis_csv(hra: Hra, rozpis: dict, metoda: str | None) -> str:
    """CSV (středník, UTF-8 s BOM pro Excel) s hlavičkou: nadpis, hra, metoda, upozornění a 18+."""
    out = io.StringIO()
    out.write("﻿")
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    pools = {p.name: p.label for p in hra.pools}
    w.writerow([NADPIS])
    w.writerow([UPOZORNENI])
    w.writerow([UPOZORNENI_18])
    w.writerow(["Loterie", hra.name])
    if metoda:
        w.writerow(["Metoda", metoda])
    w.writerow(["Typ sázky", rozpis["typ"]["nazev"], rozpis["rezim"]["nazev"]])
    for name, values in rozpis["cisla"].items():
        w.writerow([pools.get(name, name), " ".join(map(str, values))])
    w.writerow(["Počet sázek", rozpis["pocet_sazek"]])
    w.writerow(["Cena celkem (Kč)", _cislo(rozpis["cena_celkem"]) or "neuvedena"])
    w.writerow([])
    w.writerow(["Sázka", "Druh", "Čísla", "Doplňková čísla", "Cena (Kč)", "Společně v historii", "Očekáváno",
                "p", "q (BH)"])
    for s in rozpis["sazky"]:
        h = s.get("historie") or {}
        doplnkova = " | ".join(f"{pools.get(k, k)}: {' '.join(map(str, v))}" for k, v in s["doplnkova"].items())
        w.writerow([s["poradi"], s["druh"], " ".join(map(str, s["cisla"])), doplnkova, _cislo(s["cena"]),
                    h.get("spolecne", ""), _cislo(h.get("ocekavano")), _cislo(h.get("p"), 4), _cislo(h.get("q"), 4)])
    return out.getvalue()
