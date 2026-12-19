"""Registr všech karet v pořadí původní aplikace a sloučení s konfigurací z databáze.

Výchozí pořadí, viditelnost zdarma a parametry odpovídají stavu před zavedením konfigurace;
řádek v tabulce `card_configs` je mění pro jednu hru.
"""
from dataclasses import dataclass

from app.games import Hra
from app.karty import model, model2, testy, verejne
from app.karty.zaklad import ChybaParametru, Karta

KROK_PORADI = 10

REGISTR: tuple[Karta, ...] = (
    *verejne.KARTY_VEREJNE,
    *model.KARTY,
    *model2.KARTY,
    verejne.KARTA_DALSI_OSUDI,
    *testy.KARTY_ZACATEK,
    *verejne.KARTY_TESTU_ZACATEK,
    *testy.KARTY_STRUKTURY,
    *testy.KARTY_HLAVNI_OSUDI,
    *verejne.KARTY_TESTU_KONEC,
)
KARTY: dict[str, Karta] = {k.klic: k for k in REGISTR}
assert len(KARTY) == len(REGISTR), "klíče karet musí být jedinečné"


def vychozi_poradi(klic: str) -> int:
    """Výchozí pozice karty (pořadí v registru × KROK_PORADI)."""
    return [k.klic for k in REGISTR].index(klic) * KROK_PORADI


@dataclass
class NastaveniKarty:
    """Platné nastavení jedné karty pro jednu hru (registr + případný řádek z DB)."""

    karta: Karta
    enabled: bool
    public: bool
    position: int
    params: dict

    @property
    def klic(self) -> str:
        return self.karta.klic


def vychozi_nastaveni(hra: Hra, karta: Karta) -> NastaveniKarty:
    """Nastavení karty bez řádku v DB."""
    return NastaveniKarty(karta, True, karta.verejna, vychozi_poradi(karta.klic), karta.vychozi_parametry(hra))


def sluc_konfiguraci(hra: Hra, radky: dict[str, dict] | None = None) -> list[NastaveniKarty]:
    """Nastavení všech karet seřazené podle pozice. `radky`: klíč karty -> {enabled, public, position, params}.

    Neplatné uložené parametry (např. po změně registru) se nahradí výchozími hodnotami.
    """
    radky = radky or {}
    out = []
    for karta in REGISTR:
        n = vychozi_nastaveni(hra, karta)
        row = radky.get(karta.klic)
        if row:
            n.enabled, n.public, n.position = bool(row["enabled"]), bool(row["public"]), int(row["position"])
            for name, value in (row.get("params") or {}).items():
                try:
                    n.params[name] = karta.over_parametry(hra, {name: value})[name]
                except ChybaParametru:
                    continue
        out.append(n)
    out.sort(key=lambda n: (n.position, vychozi_poradi(n.klic)))
    return out


def aktivni_karty(hra: Hra, konfigurace: list[NastaveniKarty]) -> list[NastaveniKarty]:
    """Zapnuté karty, které pro hru dávají smysl, v nastaveném pořadí."""
    return [n for n in konfigurace if n.enabled and n.karta.plati(hra)]
