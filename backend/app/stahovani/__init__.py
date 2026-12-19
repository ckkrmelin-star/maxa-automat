"""Registr zdrojů tahů pro automatické stahování (`python -m app.cli stahni`).

Zdroj je modul v tomto balíčku s třídou označenou `@registruj_zdroj` (viz docs/stahovani.md
a šablonu `ukazka.py`). `nacti_zdroje()` naimportuje všechny moduly balíčku kromě
`zaklad` a `ukazka`; ukázkový zdroj se registruje jen při `APP_STAHOVANI_UKAZKA=1` a nahradí
skutečný zdroj MAXA.
"""
import importlib
import os
import pkgutil

from app.games import GAMES
from app.stahovani.zaklad import Zdroj

ZDROJE: dict[str, Zdroj] = {}
_VYNECHANE_MODULY = {"zaklad", "ukazka"}


def registruj_zdroj(trida: type) -> type:
    """Dekorátor třídy zdroje: vytvoří instanci (bez argumentů) a zapíše ji pod `trida.hra`.

    Jedna hra = jeden zdroj; druhý jiný zdroj pro stejnou hru je chyba.
    """
    slug = getattr(trida, "hra", None)
    if slug not in GAMES:
        raise ValueError(f"{trida.__name__}: neznámá hra {slug!r}, povoleno: {', '.join(sorted(GAMES))}")
    stavajici = ZDROJE.get(slug)
    if stavajici is not None and type(stavajici).__qualname__ != trida.__qualname__:
        raise ValueError(f"Hra {slug} už má zdroj {type(stavajici).__name__}, nelze přidat {trida.__name__}")
    instance = trida()
    if not isinstance(instance, Zdroj):
        raise TypeError(f"{trida.__name__} neodpovídá rozhraní Zdroj (hra, stahni(od))")
    ZDROJE[slug] = instance
    return trida


def nacti_zdroje() -> dict[str, Zdroj]:
    """Naimportuje moduly se zdroji (tím se zaregistrují) a vrátí registr."""
    for modul in pkgutil.iter_modules(__path__):
        if modul.name not in _VYNECHANE_MODULY and not modul.name.startswith("_"):
            importlib.import_module(f"{__name__}.{modul.name}")
    if os.environ.get("APP_STAHOVANI_UKAZKA") == "1":
        from app.stahovani.ukazka import UkazkovyZdroj

        ZDROJE.pop(UkazkovyZdroj.hra, None)  # ukázka místo skutečného zdroje (bez sítě)
        registruj_zdroj(UkazkovyZdroj)
    return ZDROJE
