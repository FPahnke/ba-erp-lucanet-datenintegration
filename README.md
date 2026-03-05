# PoC: kVASy -> LucaNet – Anleitung & Testdaten

Diese Dateien gehoeren zum Proof of Concept meiner Bachelorarbeit.
Das Skript reichert SuSa-Exporte aus kVASy mit dem jeweiligen
Konzernpartner an, damit LucaNet anschliessend die Aufwandskonsolidierung
automatisch durchfuehren kann.

---

## Was ist hier drin?

| Datei                               | Wofuer?                                                          |
|-------------------------------------|------------------------------------------------------------------|
| `kvasy_to_lucanet_poc.py`           | Das Hauptskript (liegt im uebergeordneten Ordner)                |
| `susa_beispiel.csv`                 | **Durchlauf 1** – Gutfall: 1.050 Zeilen, vollstaendiges Mapping  |
| `partner_mapping.csv`               | **Durchlauf 1** – Vollstaendiges Mapping (56 IC-Konten)          |
| `susa_schlechter_fall.csv`          | **Durchlauf 2** – Schlechtfall: 1.040 Zeilen mit Problemfaellen  |
| `partner_mapping_unvollstaendig.csv`| **Durchlauf 2** – Nur 30 von 56 Konten eingetragen (~54%)        |

**Hinweis zu den Testdaten:** Die Kontonummern und Bezeichnungen
basieren auf der realen Kontenstruktur der Stadtwerke Stralsund.
Alle Betraege wurden synthetisch generiert und entsprechen keinen
tatsaechlichen Buchungswerten.

---

## Voraussetzungen

- Python 3.10 oder neuer
- Die Bibliothek `pandas` muss installiert sein

Python-Version pruefen:
```
python --version
```

Pandas installieren falls noch nicht vorhanden:
```
pip install pandas
```

---

## Zweiter Durchlauf – Schlechtfall demonstrieren

Der zweite Datensatz zeigt bewusst einen fehlerhaften Zustand
wie er in der Praxis vorkommen kann:

**Problem 1 – Unvollstaendiges Mapping (~45% der IC-Konten fehlen)**
Das Mapping enthaelt nur 30 von 56 bekannten IC-Konten. Dazu kommen
neue Konten (130095, 130096, 350095 usw.) die noch gar nicht
angelegt wurden. Ergebnis: IC-Abdeckung unter 50%, grosse Klaerliste.

**Problem 2 – Falsche Periode (60 Nachbuchungen aus Dez 2025)**
60 Zeilen tragen noch die Periode 2025-12 obwohl der Lauf fuer
2026-01 durchgefuehrt wird. Das Skript erkennt und meldet diese
Abweichung, bricht aber nicht ab.

Aufruf Durchlauf 2:
```
python kvasy_to_lucanet_poc.py --input susa_schlechter_fall.csv --mapping partner_mapping_unvollstaendig.csv --period 2026-01 --outdir ausgabe_schlechter_fall
```

Erwartetes Ergebnis:
```
[3/5] Daten vorbereiten...
     Warnung: 60 Zeilen haben eine andere Periode als '2026-01'

[4/5] Partner-Anreicherung...
     IC-Konten gefunden     :      490
     Partner zugeordnet     :      228
     Ungeklaert (neu)       :      262
     IC-Abdeckung           :    46.5%
     Warnung: 262 IC-Konten nicht im Mapping - bitte pruefen!

  ERGEBNIS: Abgeschlossen mit Warnungen - bitte Protokoll pruefen
```

Der Summenabgleich bleibt trotzdem gruen – die Daten gehen nicht
verloren, aber die fehlenden Partner machen eine automatische
Konsolidierung in LucaNet unmoeglich bis die Klaerliste abgearbeitet ist.

---

## Ausfuehren

Alle Dateien in einen Ordner legen und diesen Befehl eingeben
(alles in einer Zeile):

```
python kvasy_to_lucanet_poc.py --input susa_beispiel.csv --mapping partner_mapping.csv --period 2026-01 --outdir ausgabe
```

Der Ordner `ausgabe` wird automatisch angelegt.

---

## Was passiert dann?

Das Skript laeuft in 5 Schritten durch:

```
[1/5] Dateien einlesen...
[2/5] Pflichtfelder pruefen...
[3/5] Daten vorbereiten...
[4/5] Partner-Anreicherung...
[5/5] Summenabgleich und Export...
```

Im Ordner `ausgabe` liegen danach zwei Dateien:

| Datei                          | Inhalt                                               |
|--------------------------------|------------------------------------------------------|
| `lucanet_import_2026-01_*.csv` | Angereicherte Importdatei fuer LucaNet               |
| `protokoll_2026-01_*.txt`      | Zusammenfassung des Laufs mit allen Kennzahlen       |

Falls Konten im Mapping fehlen kommt noch dazu:

| Datei                          | Inhalt                                               |
|--------------------------------|------------------------------------------------------|
| `ungeklaert_2026-01_*.csv`     | Zeilen denen kein Partner zugeordnet werden konnte   |

---

## Was macht das Skript genau?

Das Skript liest den SuSa-Export ein und prueft zuerst ob alle
Pflichtfelder vorhanden sind. Dann schaut es fuer jedes Konto
ob es ein Intercompany-Konto ist (Kontenbereich 130xxx oder 350xxx).
Wenn ja, wird der passende Partner aus der Mapping-Tabelle
herausgesucht und als neue Spalte "Partner" angehaengt.

Alle anderen Konten bekommen eine leere Partner-Spalte - die
brauchen keinen Partner weil sie nicht konsolidierungsrelevant sind.

Am Ende wird geprueft ob die Summe der Endsalden vor und nach
der Verarbeitung identisch ist (Summenabgleich). Das stellt
sicher dass keine Daten verloren gegangen sind.

Die eigentliche Konsolidierung laeuft dann in LucaNet - das
Skript liefert dafuer nur die vorbereiteten Daten.

---

## Aufbau der Eingabedateien

### susa_beispiel.csv

| Spalte                    | Pflicht? | Beispiel            |
|---------------------------|----------|---------------------|
| Kontenklasse              | Nein     | 1                   |
| Fibu-Konto Kontonummer    | Ja       | 130010              |
| Fibu-Konto Bezeichnung    | Nein     | Forderungen gg.SWSE |
| Fibu-Konto Bezeichnung 2  | Nein     | SWS                 |
| Anfangssaldo              | Nein     | 125000,00           |
| Sollbuchungen             | Nein     | 4500000,00          |
| Habenbuchungen            | Nein     | 3800000,00          |
| Endsaldo                  | Ja*      | 825000,00           |

*Endsaldo wird fuer den Summenabgleich verwendet. Wenn die Spalte
fehlt wird der Summenabgleich uebersprungen - kein Abbruch.

Das Skript erkennt die Spaltennamen automatisch. Wenn dein Export
andere Namen hat (z.B. nur "Konto" statt "Fibu-Konto Kontonummer")
funktioniert das trotzdem solange einer der bekannten Namen passt.

### partner_mapping.csv

| Spalte          | Inhalt                                    |
|-----------------|-------------------------------------------|
| Konto           | IC-Kontonummer (z.B. 130010)              |
| Kontobezeichnung| Bezeichnung aus kVASy (nur zur Info)      |
| Partner         | Konzernkuerzel in LucaNet (z.B. SWSE)     |

Nur IC-Konten muessen hier eingetragen sein. Normale Bilanz- und
GuV-Konten gehoeren nicht ins Mapping.

---

## Erwartete Ausgabe

```
[4/5] Partner-Anreicherung...
     IC-Konten gefunden     :      350
     Partner zugeordnet     :      350
     Ungeklaert (neu)       :        0
     Nicht-IC Konten        :      700 (kein Partner noetig)
     IC-Abdeckung           :   100.0%

[5/5] Summenabgleich und Export...
     Summenabgleich OK - keine Betraege verloren

  ERGEBNIS: Erfolgreich abgeschlossen
```

---

## Haeufige Fehler

**"Datei nicht gefunden"**
→ Alle Dateien muessen im selben Ordner liegen wie das Skript,
  oder den vollstaendigen Pfad angeben.

**"Keine Kontospalte gefunden"**
→ Der Spaltenname im Export weicht ab. Das Skript sucht nach:
  "Fibu-Konto Kontonummer", "Konto" oder "Kontonummer".
  Spaltennamen in der CSV pruefen.

**"Abdeckung unter 90%"**
→ Mehrere IC-Konten fehlen in der partner_mapping.csv.
  Die Klaerliste im Ausgabeordner zeigt welche Konten betroffen sind.

**ParserError / tokenizing error**
→ Die CSV hat ungleichmaessige Spaltenanzahlen (z.B. Summenzeilen
  am Ende des Exports). Das Skript ueberspringt solche Zeilen
  automatisch - kein manueller Eingriff noetig.

---

*Erstellt im Rahmen einer Bachelorarbeit an der Hochschule Stralsund.
Kontenstruktur basiert auf den Stadtwerken Stralsund.
Alle Betraege sind synthetisch generiert.*
