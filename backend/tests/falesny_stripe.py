"""Falešný StripeClient pro testy: zaznamenává volání místo skutečných požadavků na Stripe."""
from types import SimpleNamespace

from app import stripe_api
from app.config import nacti_nastaveni


class _Seznam:
    """Náhrada ListObject: `.data` a `.auto_paging_iter()`."""

    def __init__(self, data):
        self.data = list(data)

    def auto_paging_iter(self):
        return iter(self.data)


class _Polozka:
    """Náhrada položky objednávky (LineItem) s metodou to_dict()."""

    def __init__(self, price):
        self.price = price

    def to_dict(self):
        return {"price": self.price}


class _Sluzba:
    """Falešná služba StripeClient (např. klient.v1.prices) zaznamenávající volání."""

    def __init__(self, fake, nazev, prefix):
        self.fake, self.nazev, self.prefix = fake, nazev, prefix

    def create(self, params=None, options=None):
        return self.fake.zaznam(f"{self.nazev}.create", self.prefix, params)

    def update(self, oid, /, params=None, options=None):
        self.fake.volani.append((f"{self.nazev}.modify", oid, params))
        return SimpleNamespace(id=oid)

    def delete(self, oid, /, params=None, options=None):
        self.fake.volani.append((f"{self.nazev}.delete", oid))
        self.fake.selhani(f"{self.nazev}.delete")
        return SimpleNamespace(id=oid, deleted=True)

    def cancel(self, oid, /, params=None, options=None):
        self.fake.volani.append((f"{self.nazev}.cancel", oid))
        self.fake.selhani(f"{self.nazev}.cancel")
        return SimpleNamespace(id=oid, status="canceled")

    def expire(self, oid, /, params=None, options=None):
        self.fake.volani.append((f"{self.nazev}.expire", oid))
        return SimpleNamespace(id=oid, status="expired")

    def list(self, params=None, options=None):
        self.fake.volani.append((f"{self.nazev}.list", params))
        self.fake.selhani(f"{self.nazev}.list")
        return _Seznam(self.fake.seznamy.get(self.nazev, []))


class _PolozkyObjednavky:
    def __init__(self, fake):
        self.fake = fake

    def list(self, session, /, params=None, options=None):
        self.fake.volani.append(("checkout.line_items", session))
        return _Seznam(_Polozka(p) for p in self.fake.polozky.get(session, []))


class FalesnyStripe:
    """Zaznamená volání Stripe API (přes StripeClient) místo skutečných požadavků.

    `polozky[session_id]` = ceny položek objednávky, `seznamy[služba]` = výsledky list(),
    `chyby[volání]` = výjimka, kterou dané volání vyhodí.
    """

    def __init__(self, monkeypatch):
        self.volani = []
        self.n = 0
        self.klice = []
        self.polozky: dict[str, list[dict]] = {}
        self.seznamy: dict[str, list] = {}
        self.chyby: dict[str, Exception] = {}
        monkeypatch.setenv("APP_STRIPE_SECRET_KEY", "sk_test_x")
        nacti_nastaveni.cache_clear()
        sessions = _Sluzba(self, "checkout", "cs")
        sessions.line_items = _PolozkyObjednavky(self)
        self.v1 = SimpleNamespace(
            products=_Sluzba(self, "product", "prod"), prices=_Sluzba(self, "price", "price"),
            customers=_Sluzba(self, "customer", "cus"), subscriptions=_Sluzba(self, "subscription", "sub"),
            checkout=SimpleNamespace(sessions=sessions))
        monkeypatch.setattr(stripe_api, "stripe_klient", lambda key: self.klice.append(key) or self)

    def zaznam(self, name, prefix, params):
        self.n += 1
        self.volani.append((name, params))
        return SimpleNamespace(id=f"{prefix}_{self.n}", url=f"https://stripe.test/{prefix}_{self.n}")

    def selhani(self, name):
        if name in self.chyby:
            raise self.chyby[name]

    def jen(self, name):
        return [v for v in self.volani if v[0] == name]
