"""Ukázkový zdroj tahů MAXA — šablona pro skutečné zdroje, nečte síť.

Není registrovaný: nacti_zdroje() ho přidá jen při APP_STAHOVANI_UKAZKA=1 (a testy).
Skutečný zdroj vznikne zkopírováním tohoto souboru (např. `app/stahovani/maxa.py`),
nahrazením `_nacti_surova_data` za stažení a rozbor stránky/API a přidáním dekorátoru:

    from app.stahovani import registruj_zdroj

    @registruj_zdroj
    class ZdrojMaxa:
        hra = "maxa"
        def stahni(self, od): ...

Čísla tu generuje pevně nasazený generátor náhody, takže opakované běhy dají stejné tahy.
"""
import random
from datetime import date, datetime, time, timedelta

from app.sources.types import VstupniTah

CASY_TAHU = {"odpoledne": time(14, 10), "vecer": time(18, 10)}  # stejné jako app.importer
VYCHOZI_HISTORIE_DNU = 7  # kolik dní vrátit při od=None (skutečný zdroj vrátí, co umí)


class UkazkovyZdroj:
    """Dva tahy MAXA denně (odpoledne, večer) od `od` do včerejška."""

    hra = "maxa"

    def __init__(self, dnes: date | None = None):
        self.dnes = dnes  # pro testy; None = skutečné dnešní datum

    def stahni(self, od: datetime | None) -> list[VstupniTah]:
        """Vrátí tahy vylosované od `od` (včetně). Skutečný zdroj tu stáhne a rozebere data."""
        tahy = []
        for zaznam in self._nacti_surova_data(od):
            drawn_at = datetime.combine(zaznam["den"], CASY_TAHU[zaznam["cas"]])  # pražský čas bez zóny
            if od is not None and drawn_at < od:
                continue
            tahy.append(VstupniTah(
                game=self.hra,
                # Stabilní klíč tahu u zdroje; pro MAXA stejný tvar jako historie a ruční nahrávky.
                source_id=f"{zaznam['den'].isoformat()}|{zaznam['cas']}",
                line=1,
                drawn_at=drawn_at,
                slot=zaznam["cas"],
                numbers={"main": zaznam["cisla"]},  # osudí podle app.games, čísla v pořadí tažení
                meta={"zdroj": "ukazka"},
            ))
        return tahy

    def _nacti_surova_data(self, od: datetime | None) -> list[dict]:
        """Náhrada za HTTP požadavek: deterministická „surová“ data jako ze stránky."""
        dnes = self.dnes or date.today()
        den = od.date() if od else dnes - timedelta(days=VYCHOZI_HISTORIE_DNU)
        zaznamy = []
        while den < dnes:
            for cas in CASY_TAHU:
                rng = random.Random(f"{den}|{cas}")
                zaznamy.append({"den": den, "cas": cas, "cisla": rng.sample(range(1, 50), 6)})
            den += timedelta(days=1)
        return zaznamy
