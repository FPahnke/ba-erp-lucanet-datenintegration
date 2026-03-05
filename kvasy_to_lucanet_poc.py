import argparse
import os
import sys
import datetime
import pandas as pd


PROTOKOLL_PFAD = ""

def log(text):
    print(text)
    if PROTOKOLL_PFAD:
        with open(PROTOKOLL_PFAD, "a", encoding="utf-8") as f:
            f.write(text + "\n")




def parse_betrag(wert):
    try:
        return float(str(wert).strip().replace(".", "").replace(",", "."))
    except Exception:
        return None



# CSV einlesen 

def lese_csv(pfad):
    for enc in ["utf-8-sig", "cp1252", "ISO-8859-1"]:
        try:
            df = pd.read_csv(pfad, sep=";", dtype=str, encoding=enc)
            if enc != "utf-8-sig":
                log(f"     Hinweis: Datei '{os.path.basename(pfad)}' wurde mit {enc} gelesen")
            return df
        except UnicodeDecodeError:
            continue
        except FileNotFoundError:
            log(f"     ABBRUCH: Datei nicht gefunden: {pfad}")
            sys.exit(1)
    log(f"     ABBRUCH: Datei konnte mit keinem Encoding gelesen werden: {pfad}")
    sys.exit(1)



# Hauptprogramm

def main():
    global PROTOKOLL_PFAD

    parser = argparse.ArgumentParser(
        description="PoC: kVASy SuSa-Daten anreichern fuer LucaNet-Import"
    )
    parser.add_argument("--input",          required=True,
                        help="SuSa-Export aus kVASy (CSV)")
    parser.add_argument("--mapping",        required=True,
                        help="Partner-Mapping CSV (Konto -> Partner)")
    parser.add_argument("--period",         required=True,
                        help="Erwartete Periode, z.B. 2026-01")
    parser.add_argument("--outdir",         required=True,
                        help="Ausgabeordner")
    args = parser.parse_args()

    os.makedirs(args.outdir, exist_ok=True)

    jetzt = datetime.datetime.now()
    zeitstempel = jetzt.strftime("%Y%m%d_%H%M%S")
    PROTOKOLL_PFAD = os.path.join(args.outdir, f"protokoll_{args.period}_{zeitstempel}.txt")

    log("=" * 60)
    log(f"  PoC kVASy -> LucaNet  |  {jetzt.strftime('%d.%m.%Y %H:%M:%S')}")
    log("=" * 60)
    log(f"  Input            : {args.input}")
    log(f"  Partner-Mapping  : {args.mapping}")
    log(f"  Periode          : {args.period}")
    log(f"  Ausgabe          : {args.outdir}")
    log("=" * 60)


   
    # Schritt 1 Dateien einlesen
    
    log("\n[1/5] Dateien einlesen...")

    df = lese_csv(args.input)
    df_mapping = lese_csv(args.mapping)

    log(f"     {len(df)} Zeilen aus SuSa gelesen")
    log(f"     {len(df_mapping)} Konten im Partner-Mapping")


    
    # Schritt 2: Pflichtfelder pruefen
    log("\n[2/5] Pflichtfelder pruefen...")

    # Spaltennamen normalisieren (fuehrendes/nachfolgendes Leerzeichen entfernen)
    df.columns = df.columns.str.strip()

    # Ich schaue nach den kVASy-typischen Spaltennamen aus der SuSa-Auswertung
    moegliche_konto_spalten  = ["Fibu-Konto Kontonummer", "Konto", "Kontonummer"]
    moegliche_betrag_spalten = ["Endsaldo", "Betrag", "Saldo", "Sollbuchungen"]

    konto_spalte  = next((s for s in moegliche_konto_spalten  if s in df.columns), None)
    betrag_spalte = next((s for s in moegliche_betrag_spalten if s in df.columns), None)

    if not konto_spalte:
        log(f"     ABBRUCH: Keine Kontospalte gefunden. Erwartet: {moegliche_konto_spalten}")
        log(f"     Vorhandene Spalten: {list(df.columns)}")
        sys.exit(1)

    if not betrag_spalte:
        log(f"     Warnung: Keine Betragsspalte gefunden. Summenabgleich nicht moeglich.")

    log(f"     Kontospalte  : '{konto_spalte}'")
    log(f"     Betragsspalte: '{betrag_spalte or 'nicht gefunden'}'")
    log("     Pflichtfeld-Pruefung OK")


    
    # Schritt 3: Daten vorbereiten
    
    log("\n[3/5] Daten vorbereiten...")

    df[konto_spalte] = df[konto_spalte].astype(str).str.strip()

    # Betrag verarbeiten falls vorhanden
    summe_input = None
    if betrag_spalte:
        betraege = []
        fehler = 0
        for i, wert in enumerate(df[betrag_spalte]):
            b = parse_betrag(wert)
            if b is None and str(wert).strip() not in ["", "nan"]:
                fehler += 1
                betraege.append(0.0)
            else:
                betraege.append(b if b is not None else 0.0)

        df[betrag_spalte] = betraege
        summe_input = round(sum(betraege), 2)
        if fehler > 0:
            log(f"     Warnung: {fehler} Betraege konnten nicht geparst werden")
        log(f"     Summe Endsaldo: {summe_input:,.2f}")

    # Periodencheck falls Periode-Spalte vorhanden
    if "Periode" in df.columns:
        falsch = df[df["Periode"].astype(str) != args.period]
        if len(falsch) > 0:
            log(f"     Warnung: {len(falsch)} Zeilen haben eine andere Periode als '{args.period}'")
        else:
            log("     Periodencheck OK")

    log(f"     {len(df)} Zeilen vorbereitet")


    
    # Schritt 4: Partner-Anreicherung
    
    log("\n[4/5] Partner-Anreicherung...")

    if "Konto" not in df_mapping.columns or "Partner" not in df_mapping.columns:
        log(f"     ABBRUCH: Partner-Mapping braucht Spalten 'Konto' und 'Partner'.")
        log(f"     Gefunden: {list(df_mapping.columns)}")
        sys.exit(1)

    df_mapping["Konto"] = df_mapping["Konto"].astype(str).str.strip()

    # Mapping als Dictionary fuer schnelle Suche
    partner_dict = dict(zip(df_mapping["Konto"], df_mapping["Partner"]))

    # Nur IC-Konten bekommen einen Partner (130xxx / 350xxx)
    # Alle anderen Konten bekommen eine leere Partner-Spalte
    def partner_zuordnen(konto):
        konto_str = str(konto).strip()
        # Nur IC-Kontenkreise beruecksichtigen
        if konto_str.startswith("130") or konto_str.startswith("350"):
            return partner_dict.get(konto_str, "UNGEKLAERT")
        return ""  # kein IC-Konto -> kein Partner noetig

    df["Partner"] = df[konto_spalte].apply(partner_zuordnen)

    # Auswertung
    ic_zeilen       = df[df["Partner"] != ""]
    zugeordnet      = df[(df["Partner"] != "") & (df["Partner"] != "UNGEKLAERT")]
    ungeklaert      = df[df["Partner"] == "UNGEKLAERT"]

    abdeckung = (len(zugeordnet) / len(ic_zeilen) * 100) if len(ic_zeilen) > 0 else 100

    log(f"     IC-Konten gefunden     : {len(ic_zeilen)}")
    log(f"     Partner zugeordnet     : {len(zugeordnet)}")
    log(f"     Ungeklaert (neu)       : {len(ungeklaert)}")
    log(f"     Nicht-IC Konten        : {len(df) - len(ic_zeilen)} (kein Partner noetig)")
    log(f"     IC-Abdeckung           : {abdeckung:.1f}%")

    if len(ungeklaert) > 0:
        log(f"     Warnung: {len(ungeklaert)} IC-Konten nicht im Mapping - bitte pruefen!")



  
    # Schritt 5: Summenabgleich + Export
    
    log("\n[5/5] Summenabgleich und Export...")

    if betrag_spalte and summe_input is not None:
        summe_output = round(df[betrag_spalte].sum(), 2)
        differenz = round(summe_input - summe_output, 2)
        log(f"     Summe Input  : {summe_input:,.2f}")
        log(f"     Summe Output : {summe_output:,.2f}")
        log(f"     Differenz    : {differenz:,.2f}")
        if abs(differenz) <= 0.01:
            log("     Summenabgleich OK - keine Betraege verloren")
        else:
            log("     WARNUNG: Summenabgleich fehlgeschlagen!")
    else:
        log("     Summenabgleich uebersprungen (keine Betragsspalte)")

    # Exportdateien
    zeitstempel2 = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    import_datei  = os.path.join(args.outdir, f"lucanet_import_{args.period}_{zeitstempel2}.csv")
    klaer_datei   = os.path.join(args.outdir, f"ungeklaert_{args.period}_{zeitstempel2}.csv")

    df.to_csv(import_datei, sep=";", index=False, decimal=",", encoding="utf-8-sig")

    if len(ungeklaert) > 0:
        ungeklaert.to_csv(klaer_datei, sep=";", index=False, decimal=",", encoding="utf-8-sig")
        log(f"     Klaerliste gespeichert  : {klaer_datei}")

    log(f"     Importdatei gespeichert : {import_datei}")
    log(f"     Protokoll gespeichert   : {PROTOKOLL_PFAD}")

    log("\n" + "=" * 60)
    hat_probleme = len(ungeklaert) > 0 or abdeckung < 90.0
    if hat_probleme:
        log("  ERGEBNIS: Abgeschlossen mit Warnungen - bitte Protokoll pruefen")
    else:
        log("  ERGEBNIS: Erfolgreich abgeschlossen")
    log("=" * 60 + "\n")


if __name__ == "__main__":
    main()
