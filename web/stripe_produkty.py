#!/usr/bin/env python3
"""
Vytvoření produktů a cen v Stripe (TEST režim) pro Historie Loterie.

Pro každou loterii vytvoří:
  * 1 produkt  (Historie Loterie PRO – <název>, metadata lottery_id)
  * 3 ceny v CZK:
      - týdenní  = ONE-TIME (bez opakování, zkušební vstup na 7 dní)
      - měsíční  = RECURRING (1 měsíc)
      - čtvrtletní = RECURRING (3 měsíce)

Skript je idempotentní: pokud produkt se stejným názvem už existuje,
využije ho a doplní jen chybějící ceny.

Spuštění:
    setx NEBOKUD ne ... (ne)
    $env:STRIPE_KEY = "sk_test_..."   (PowerShell)
    python web/stripe_produkty.py
    python web/stripe_produkty.py --dry-run   (pouze kontrola, nic se nevytváří)

Výstup: mapa Price ID ve formátu pro edge funkci create-stripe-checkout.
"""
import json
import os
import sys

import requests

STRIPE_API = "https://api.stripe.com/v1"

# ============================================================================
#  KONFIGURACE PRODUKTŮ A CEN
#  (ceny v Kč; musí odpovídat web/js/sdilene.js -> LOTERIE_INFO.ceny)
# ============================================================================
PRODUKTY = [
    {
        "web_id": "maxa",                 # identifikátor používaný webem/Supabase
        "stripe_lottery_id": "maxa_2x",   # metadata dle zadání uživatele
        "nazev": "Historie Loterie PRO – Maxa 2× denně",
        "ceny": {"tyden": 78, "mesic": 270, "ctvrtleti": 690},
    },
    {
        "web_id": "megamaxa",
        "stripe_lottery_id": "megamaxa",
        "nazev": "Historie Loterie PRO – Mega Maxa",
        "ceny": {"tyden": 68, "mesic": 230, "ctvrtleti": 590},
    },
    {
        "web_id": "sportka",
        "stripe_lottery_id": "sportka",
        "nazev": "Historie Loterie PRO – Sportka",
        "ceny": {"tyden": 68, "mesic": 230, "ctvrtleti": 590},
    },
    {
        "web_id": "eurojackpot",
        "stripe_lottery_id": "eurojackpot",
        "nazev": "Historie Loterie PRO – Eurojackpot",
        "ceny": {"tyden": 58, "mesic": 190, "ctvrtleti": 490},
    },
    {
        "web_id": "extrarenta",
        "stripe_lottery_id": "extrarenta",
        "nazev": "Historie Loterie PRO – Extra renta",
        "ceny": {"tyden": 48, "mesic": 150, "ctvrtleti": 390},
    },
    {
        "web_id": "minirenta",
        "stripe_lottery_id": "minirenta",
        "nazev": "Historie Loterie PRO – Mini renta",
        "ceny": {"tyden": 48, "mesic": 150, "ctvrtleti": 390},
    },
    {
        "web_id": "20mega",
        "stripe_lottery_id": "20mega",
        "nazev": "Historie Loterie PRO – 20 Mega",
        "ceny": {"tyden": 79, "mesic": 270, "ctvrtleti": 690},
    },
]

DNY_CEST = {"tyden": "Týdenní zkušební (bez opakování)", "mesic": "Měsíční",
            "ctvrtleti": "Čtvrtletní"}


def api(klic, metoda, cesta, data=None, idempotency=None):
    headers = {"Authorization": f"Bearer {klic}"}
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    url = f"{STRIPE_API}{cesta}"
    if metoda == "POST":
        res = requests.post(url, headers=headers, data=data, timeout=30)
    else:
        res = requests.get(url, headers=headers, timeout=30)
    if res.status_code >= 400:
        raise RuntimeError(f"Stripe {metoda} {cesta} -> {res.status_code}: {res.text[:300]}")
    return res.json()


def nacti_existujici_produkty(klic):
    """Všechny aktivní produkty (max 100) + jejich ceny."""
    produkty = api(klic, "GET", "/products?limit=100&active=true")
    mapa = {}
    for p in produkty.get("data", []):
        ceny = api(klic, "GET", f"/prices?product={p['id']}&limit=50&active=true")
        mapa[p["name"]] = {
            "id": p["id"],
            "metadata": p.get("metadata", {}),
            "ceny": {c.get("nickname", ""): c for c in ceny.get("data", [])},
        }
    return mapa


def main():
    dry_run = "--dry-run" in sys.argv
    klic = os.environ.get("STRIPE_KEY") or os.environ.get("STRIPE_API_KEY")
    if not dry_run and not klic:
        print("CHYBA: nastav proměnnou STRIPE_KEY (sk_test_...).")
        print("  PowerShell:  $env:STRIPE_KEY = 'sk_test_...'")
        sys.exit(1)

    print("=" * 64)
    print("  STRIPE: vytvoření produktů a cen pro Historie Loterie")
    print(f"  Režim: {'DRY-RUN (nic se nevytváří)' if dry_run else 'SKUTEČNÉ VOLÁNÍ API'}")
    print("=" * 64)

    existujici = nacti_existujici_produkty(klic) if not dry_run else {}
    if existujici:
        print(f"Existující produkty v účtu: {len(existujici)}")
        for nazev in existujici:
            print(f"   - {nazev}")

    vysledky = {}
    for p in PRODUKTY:
        print(f"\n>>> {p['nazev']}  (metadata lottery_id={p['stripe_lottery_id']})")
        if dry_run:
            print(f"    [DRY] vytvořil bych produkt + 3 ceny "
                  f"({p['ceny']['tyden']} / {p['ceny']['mesic']} / {p['ceny']['ctvrtleti']} Kč)")
            continue

        # produkt – existuje?
        if p["nazev"] in existujici:
            prod = existujici[p["nazev"]]["id"]
            print(f"    Produkt už existuje: {prod}")
        else:
            vytv = api(klic, "POST", "/products", {
                "name": p["nazev"],
                "description": f"PRO přístup k analytice {p['nazev']} na historie-loterie.cz",
                "metadata[lottery_id]": p["stripe_lottery_id"],
                "metadata[web_lottery_id]": p["web_id"],
            }, idempotency=f"prod-{p['web_id']}")
            prod = vytv["id"]
            print(f"    Produkt vytvořen: {prod}")

        ceny_id = {}
        for typ, kc in p["ceny"].items():
            prezdivka = DNY_CEST[typ]
            # existuje už cena se stejným nickname?
            if p["nazev"] in existujici and prezdivka in existujici[p["nazev"]]["ceny"]:
                ceny_id[typ] = existujici[p["nazev"]]["ceny"][prezdivka]["id"]
                print(f"    Cena '{prezdivka}' už existuje: {ceny_id[typ]}")
                continue

            data = {
                "product": prod,
                "unit_amount": kc * 100,   # haléře
                "currency": "czk",
                "nickname": prezdivka,
                "metadata[lottery_id]": p["stripe_lottery_id"],
                "metadata[web_lottery_id]": p["web_id"],
                "metadata[typ]": typ,
            }
            if typ == "mesic":
                data["recurring[interval]"] = "month"
            elif typ == "ctvrtleti":
                data["recurring[interval]"] = "month"
                data["recurring[interval_count]"] = "3"
            # tyden = one-time (bez opakování) -> recurring se neposílá

            vytv = api(klic, "POST", "/prices", data, idempotency=f"price-{p['web_id']}-{typ}")
            ceny_id[typ] = vytv["id"]
            opakovani = "one-time" if typ == "tyden" else \
                ("měsíc" if typ == "mesic" else "3 měsíce")
            print(f"    Cena '{prezdivka}' vytvořena: {ceny_id[typ]}  "
                  f"({kc} Kč, {opakovani})")

        vysledky[p["web_id"]] = ceny_id

    if dry_run:
        print("\n[DRY-RUN] Hotovo – nic se nevytvořilo. Spusť bez --dry-run.")
        return

    print("\n" + "=" * 64)
    print("  MAPA PRO EDGE FUNKCI create-stripe-checkout")
    print("  (vlož do Supabase Edge Function)")
    print("=" * 64)
    print("const CENY = {")
    for web_id, ceny in vysledky.items():
        print(f"  {web_id}: {{")
        print(f"    weekly:   \"{ceny.get('tyden', '')}\",   // týdenní (one-time)")
        print(f"    monthly:  \"{ceny.get('mesic', '')}\",   // měsíční")
        print(f"    quarterly:\"{ceny.get('ctvrtleti', '')}\",   // čtvrtletní")
        print(f"  }},")
    print("};")
    print("""
// POZOR: u Maxy má Stripe metadata lottery_id = "maxa_2x" (dle zadání),
// ale web/Supabase používá "maxa". Ve webhooku/edge funkci je nutné
// přeložit:  maxa_2x -> maxa  (nebo posílat rovnou web_lottery_id).
//
// Týdenní cena je ONE-TIME -> checkout použije mode="payment" a webhook
// zapíše předplatné s valid_until = nyní + 7 dní (ne Stripe subscription).""")

    with open(os.path.join(os.path.dirname(__file__), "stripe_price_mapa.json"), "w", encoding="utf-8") as f:
        json.dump(vysledky, f, ensure_ascii=False, indent=2)
    print("\nUloženo i do: web/stripe_price_mapa.json")


if __name__ == "__main__":
    main()
