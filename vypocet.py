if not analyza_ok:
    print("Druhá fáze (analýza epoch) byla přeskočena, protože první fáze skončila chybou.")
else:
    if os.environ.get("CLOUD_AUTO") != "1":
        input("Základní výpočty úspěšně hotovy. Stisknutím klávesy ENTER přejdete k volbě intervalu epoch...")

    try:
        report_path = os.path.join(script_dir, "maxa_report.txt")
        print("\n" + " NASTAVENÍ VELIKOSTÍ BLOKŮ PRO ANALÝZU ".center(60, "="))
        if os.environ.get("CLOUD_AUTO") == "1":
            user_val = "1000,1500"
        else:
            user_val = input("Zadejte velikosti bloků oddělené čárkou (např. 1000,1500): ")

        intervaly = []
        for cast in user_val.split(","):
            cast = cast.strip()
            if not cast:
                continue
            try:
                hodnota = int(cast)
                if hodnota >= 30:
                    intervaly.append(hodnota)
            except ValueError:
                continue
        if not intervaly:
            intervaly = [1000]
            print("-> Vstup nebyl rozpoznán, použije se výchozí velikost bloku: 1000")

        print(f"-> Spouštím analýzu po blocích pro velikosti: {intervaly}")

        epoch_text = ""
        epoch_numbers_counter = {}
        epoch_numbers_counter_jadro = {}
        comb_t_dict = {}
        comb_p_dict = {}
        blok_vysledky = []
        posledni_blok_dle_velikosti = {}

        for interval in intervaly:
            pocet_bloku = total_draws // interval
            print(f"\n -- Velikost bloku: {interval} tahů --")
            for b in range(pocet_bloku + 1):
                start_idx = b * interval
                end_idx = min(start_idx + interval, total_draws)
                if start_idx >= total_draws:
                    break

                okno_sample = recent_first_matrix[start_idx:end_idx]
                if len(okno_sample) < 30:
                    continue

                _, hot_blok, cold_blok, _ = spocti_frekvence_a_gapy(okno_sample)
                e_blok, t_b, p_b, s_b, p_dict_b, t_dict_b = spocti_cistou_strategii(
                    okno_sample, hot_blok, cold_blok
                )

                shoda_historie = len(set(e_blok) & set(e_all))
                predchozi_e_blok = posledni_blok_dle_velikosti.get(interval)
                shoda_predchozi = len(set(e_blok) & set(predchozi_e_blok)) if predchozi_e_blok is not None else None
                posledni_blok_dle_velikosti[interval] = e_blok

                radek = (
                    f" [{interval:>5d}] Blok {start_idx + 1:5d} až {end_idx:<5d} "
                    f"| Osmička: {e_blok} | Trojice: {t_b} | Dvojice: {p_b} | Sólo: {s_b} "
                    f"| shoda s historií: {shoda_historie}/8"
                    + (f" | shoda s předchozí epochou: {shoda_predchozi}/8" if shoda_predchozi is not None else "")
                )
                print(radek)
                epoch_text += radek + "\n"
                blok_vysledky.append(
                    (interval, start_idx + 1, end_idx, e_blok, t_b, p_b, s_b, shoda_historie, shoda_predchozi)
                )

                for n in e_blok:
                    epoch_numbers_counter[n] = epoch_numbers_counter.get(n, 0) + 1

                jadro_cisla = set(t_b) | {n for pair in p_b for n in pair}
                for n in jadro_cisla:
                    epoch_numbers_counter_jadro[n] = epoch_numbers_counter_jadro.get(n, 0) + 1

                for k, v in t_dict_b.items():
                    comb_t_dict[k] = comb_t_dict.get(k, 0) + v
                for k, v in p_dict_b.items():
                    comb_p_dict[k] = comb_p_dict.get(k, 0) + v

        sorted_epoch_numbers = sorted(epoch_numbers_counter.items(), key=lambda x: x[1], reverse=True)
        e_final_epoch = sorted(num for num, _ in sorted_epoch_numbers[:8])

        trojice_stability, dvojice_stability, solo_stability = sestav_strukturu_ze_stability(
            e_final_epoch, blok_vysledky, epoch_numbers_counter
        )

        fin_osmicka, fin_triplet, fin_pairs, fin_solo = vyber_z_vazeb(
            comb_p_dict, comb_t_dict, global_hot, delayed_numbers, 8
        )

        with open(report_path, "w", encoding="utf-8") as report_file:
            report_file.write(f"Testované velikosti bloků: {intervaly}\n\n")
            report_file.write(epoch_text)
            report_file.write(f"\nOsmička stálosti (hlasování): {e_final_epoch}\n")
            report_file.write(f"Průnik všech bloků: {fin_osmicka}\n")

        polozky_bloku = ""
        for interval, start, end, e_blok, t_b, p_b, s_b, shoda_historie, shoda_predchozi in blok_vysledky:
            shoda_txt = f"shoda s historií: {shoda_historie}/8"
            if shoda_predchozi is not None:
                shoda_txt += f" · shoda s předchozí epochou: {shoda_predchozi}/8"
            polozky_bloku += (
                f'<div class="vysledek-polozka">'
                f'<div class="vysledek-nadpis">[{interval}] Blok {start}–{end} '
                f'<span style="color:var(--text-dim); font-weight:400;">({shoda_txt})</span></div>'
                f'{_vykresli_strukturu(e_blok, t_b, p_b, s_b)}'
                f'</div>'
            )

        vsechna_cisla_stability = set(epoch_numbers_counter) | set(epoch_numbers_counter_jadro)
        radky_stability = "".join(
            f"<tr><td class='mono-num'>{num:02d}</td>"
            f"<td class='mono-num'>{epoch_numbers_counter_jadro.get(num, 0)}/{len(blok_vysledky)}</td>"
            f"<td class='mono-num'>{epoch_numbers_counter.get(num, 0)}/{len(blok_vysledky)}</td></tr>"
            for num in sorted(
                vsechna_cisla_stability,
                key=lambda n: (epoch_numbers_counter_jadro.get(n, 0), epoch_numbers_counter.get(n, 0)),
                reverse=True,
            )
            if epoch_numbers_counter_jadro.get(num, 0) > 0 or epoch_numbers_counter.get(num, 0) > 0
        )

        blok_sekce_html = f"""
  <section class="card">
    <h2>Porovnání epoch</h2>
    <table>
      <thead><tr><th>Číslo</th><th>Jádro (trojice+páry)</th><th>Celkem (vč. sólo/doplnění)</th></tr></thead>
      <tbody>{radky_stability}</tbody>
    </table>
  </section>
  <section class="card">
    <h2>Analýza po blocích</h2>
    {polozky_bloku}
    <h2 style="margin-top:1.5rem;">Průnik všech bloků</h2>
    {_vykresli_strukturu(fin_osmicka, fin_triplet, fin_pairs, fin_solo)}
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Osmička stálosti (hlasování napříč bloky)</div>
      {_vykresli_strukturu(e_final_epoch, trojice_stability, dvojice_stability, solo_stability)}
    </div>
    {_legenda_html()}
  </section>"""

        souhrn_extra_html = f"""
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Průnik všech bloků</div>
      {_vykresli_strukturu(fin_osmicka, fin_triplet, fin_pairs, fin_solo)}
    </div>
    <div class="vysledek-polozka">
      <div class="vysledek-nadpis">Osmička stálosti · hlasování napříč bloky</div>
      {_vykresli_strukturu(e_final_epoch, trojice_stability, dvojice_stability, solo_stability)}
    </div>"""

        with open(html_path, "r", encoding="utf-8") as html_file:
            html_obsah_stary = html_file.read()

        if _SUMMARY_MARKER in html_obsah_stary:
            html_obsah_stary = html_obsah_stary.replace(_SUMMARY_MARKER, souhrn_extra_html)
        if _BLOCK_MARKER in html_obsah_stary:
            html_obsah_novy = html_obsah_stary.replace(_BLOCK_MARKER, blok_sekce_html)
        else:
            html_obsah_novy = html_obsah_stary + blok_sekce_html

        html_obsah_novy = _pridej_navigaci(html_obsah_novy)
        with open(html_path, "w", encoding="utf-8") as html_file:
            html_file.write(html_obsah_novy)
        print(f"[ÚSPĚCH] Výsledky analýzy po blocích doplněny do: {html_path}")

    except Exception as e:
        print(f"Chyba v analýze po blocích: {e}")
        traceback.print_exc()

# =====================================================================
#  ULOŽENÍ AKTUALIZOVANÉ HISTORIE A ODESLÁNÍ DO SUPABASE
# =====================================================================
if analyza_ok:
    if doplneno_z_recent > 0:
        with open(data_path, "w", encoding="utf-8") as f_out:
            json.dump({
                "count": len(valid_draws),
                "downloaded": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "order": "chronological_ascending",
                "draws": valid_draws,
                "dates": valid_dates,
                "times": valid_times,
            }, f_out, indent=2, ensure_ascii=False)
        print(f"[CLOUD] Aktualizován soubor {data_path} (+{doplneno_z_recent} tahů).")

    supa_url = os.environ.get("SUPABASE_URL")
    supa_key = os.environ.get("SUPABASE_KEY")
    if supa_url and supa_key:
        try:
            from supabase import create_client
            sb = create_client(supa_url, supa_key)

            hlasovani_pro_mobil = []
            if "_agr" in locals() and _agr:
                hlasovani_pro_mobil = [
                    {"cislo": c, "hlasu": h, "body": b, "analyzy": [a[0] for a in an]}
                    for c, h, b, an in _agr[:12]
                ]

            payload = {
                "cas_vypoctu": datetime.now().strftime("%d.%m.%Y %H:%M"),
                "celkem_tahu": total_draws,
                "posledni_tah": valid_draws[-1],
                "posledni_odpoledne": posledni_odpoledne_cisla,
                "posledni_vecer": posledni_vecer_cisla,
                "bod_zlomu": bod_zlomu,
                "hlasovani_top": hlasovani_pro_mobil,
                "doporucena_osmicka_vse": {
                    "cisla": e_all, "trojice": t_all, "dvojice": p_all, "solo": s_all
                },
                "finalni_desitka": {
                    "cisla": super_desitka, "trojice": super_triplet, "dvojice": super_pairs, "solo": super_solo
                },
                "prunik_bloku": {
                    "cisla": fin_osmicka if "fin_osmicka" in locals() else [],
                    "trojice": fin_triplet if "fin_triplet" in locals() else [],
                    "dvojice": fin_pairs if "fin_pairs" in locals() else [],
                    "solo": fin_solo if "fin_solo" in locals() else [],
                },
                "statistiky": {
                    "chi2_p": round(chi2_p, 4),
                    "nejdelsi_mezery": [
                        {"cislo": r["cislo"], "mezera": r["aktualni_gap"], "rekord": r["max_gap"]}
                        for r in sorted(tabulka_nejdelsi_gap, key=lambda x: -x["aktualni_gap"])[:10]
                    ],
                    "historie_5": [
                        {"datum": valid_dates[-i], "cas": valid_times[-i], "cisla": valid_draws[-i]}
                        for i in range(1, min(6, len(valid_draws) + 1))
                    ]
                }
            }

            sb.table("predikce").insert({"data": payload}).execute()
            print("[CLOUD] Výsledky úspěšně odeslány do databáze Supabase!")
        except Exception as e_supa:
            print(f"[CLOUD CHYBA] Odeslání do Supabase selhalo: {e_supa}")

print("\n" + "=" * 60)
if os.environ.get("CLOUD_AUTO") != "1":
    try:
        input("Hotovo. Stisknutím klávesy ENTER okno zavřete...")
    except EOFError:
        pass
