# Document donation kit / Dokumentenspende

**Student project, not legal advice. / Studierendenprojekt, keine Rechtsberatung.**

This kit is a plain-language request for optional, redacted documents for a
university course prototype. Donating is optional. Please share only documents
you are allowed to share and that belong to you or your organization. Do not
send another person's documents.

Dieses Dokument bittet um freiwillige, geschwärzte Belege für einen
Hochschul-Prototyp. Eine Spende ist freiwillig. Bitte teile nur Unterlagen, die
du selbst oder deine Organisation teilen darfst und die dir oder deiner
Organisation gehören. Bitte sende keine Unterlagen anderer Personen.

## Before sharing / Vor dem Teilen

- **Do not email or upload an unredacted document.** First agree with the
  project team on a direct, local handoff method. The project has no real
  mailbox or automated donation intake.
- The team must tell you where the redacted copy will be stored, who can access
  it, and the agreed deletion date before accepting it. Real-document
  collection is not active until that handoff and storage plan are confirmed.
- Keep your original. Share a copy and redact it yourself where possible.
- The team will review a second redacted copy locally before any use. Do not
  share it if important details remain visible.
- No document will be used in a public presentation as an identifiable
  document. Any use of a de-identified quote or example requires a separate
  choice below.

- **Sende oder lade keine ungeschwärzten Belege per E-Mail hoch.** Stimme
  zuerst mit dem Projektteam eine direkte lokale Übergabe ab. Das Projekt hat
  kein echtes Postfach und keine automatische Annahmestelle für Spenden.
- Das Team muss dir vor der Annahme mitteilen, wo die geschwärzte Kopie
  gespeichert wird, wer Zugriff hat und welches Löschdatum vereinbart ist.
  Die Sammlung echter Dokumente beginnt erst, wenn Übergabe und Speicherung
  geklärt sind.
- Behalte dein Original. Teile möglichst eine Kopie, die du selbst
  geschwärzt hast.
- Das Team prüft lokal eine zweite geschwärzte Kopie, bevor sie verwendet
  wird. Teile sie nicht, wenn wichtige Angaben noch lesbar sind.
- Kein Dokument wird als identifizierbares Dokument in einer öffentlichen
  Präsentation verwendet. Für ein unkenntlich gemachtes Zitat oder Beispiel
  ist unten eine separate Auswahl vorgesehen.

## What we plan to keep / Was wir speichern wollen

After you choose to share a document and the team confirms the local handoff,
the planned project copy contains:

- the redacted document copy, labelled with a random donation ID and document
  category;
- only the billing or travel period needed for the prototype;
- extracted activity values, units, and short evidence quotes needed to check
  the result; and
- your consent choices and the deletion date, stored separately from the
  document where practical.

The project does not need your name, home or billing address, email, phone
number, IBAN, customer/account/contract number, booking reference, or payment
details. The local redaction tool writes a log with category counts, not the
detected values. It rasterizes PDFs, so the resulting copy is not searchable
text.

Nach deiner Zustimmung und einer vom Team bestätigten lokalen Übergabe soll
die Projektkopie enthalten:

- eine geschwärzte Dokumentkopie mit zufälliger Spenden-ID und Dokumenttyp;
- nur den für den Prototyp benötigten Abrechnungs- oder Reisezeitraum;
- extrahierte Aktivitätswerte, Einheiten und kurze Belegzitate, die zur
  Prüfung des Ergebnisses erforderlich sind; und
- deine Auswahl zur Zustimmung und das Löschdatum, soweit praktikabel
  getrennt vom Dokument gespeichert.

Dein Name, Wohn- oder Rechnungsadresse, E-Mail, Telefonnummer, IBAN,
Kunden-/Konto-/Vertragsnummer, Buchungsreferenz und Zahlungsangaben werden
nicht benötigt. Das lokale Schwärzungsprogramm protokolliert Kategorien und
Anzahlen, nicht die erkannten Werte. Es wandelt PDFs in Bilder um; die
geschwärzte Kopie ist daher nicht durchsuchbarer Text.

## Redaction guide / Anleitung zum Schwärzen

Remove or cover these details on every page, including footers, QR codes, and
barcodes:

- names, signatures, home/work addresses, postcodes, and personal account
  holder details;
- IBANs, bank details, customer, meter, contract, invoice, and booking numbers;
- email addresses, phone numbers, access codes, and payment-card details; and
- QR codes, barcodes, and any user-specific link or token.

Schwärze auf jeder Seite, auch in Fußzeilen und QR-/Strichcodes:

- Namen, Unterschriften, Privat-/Arbeitsadressen, Postleitzahlen und
  persönliche Kontoinhaberdaten;
- IBANs, Bankdaten sowie Kunden-, Zähler-, Vertrags-, Rechnungs- und
  Buchungsnummern;
- E-Mail-Adressen, Telefonnummern, Zugangscodes und Zahlungskartendaten; und
- QR-/Strichcodes sowie individuelle Links oder Zugangstoken.

### Optional local redaction tool / Optionales lokales Werkzeug

The tool runs OCR and barcode detection on this computer only. It has no upload
or network feature. Install the Python extra and local Tesseract OCR first:

```bash
brew install tesseract tesseract-lang
python -m pip install -e ".[redact]"
python -m tools.redact path/to/copy.pdf --terms-file path/to/private-terms.txt
```

On Debian/Ubuntu, install Tesseract and both language packs with
`sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-deu` instead.
The terms file should contain one extra name or identifier per line;
keep it local and delete it when finished. The tool shows a preview and writes
the redacted copy only after you enter `y`. The default output is
`<filename>.redacted.<extension>` and the log is next to it.

Das Werkzeug führt OCR und Strichcode-Erkennung nur auf diesem Computer aus.
Es hat keine Upload- oder Netzwerkfunktion. Installiere zuerst das Python-Extra
und lokal Tesseract OCR:

```bash
brew install tesseract tesseract-lang
python -m pip install -e ".[redact]"
python -m tools.redact kopie.pdf --terms-file private-begriffe.txt
```

Unter Debian/Ubuntu installiere Tesseract und beide Sprachpakete mit
`sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-deu`.
Die lokale Begriffsdatei enthält pro Zeile
einen weiteren Namen oder eine Kennung. Bewahre sie lokal auf und lösche sie
anschließend. Das Werkzeug zeigt eine Vorschau und schreibt die geschwärzte
Kopie erst nach Eingabe von `y`. Standardmäßig heißt die Ausgabe
`<dateiname>.redacted.<endung>`; das Protokoll liegt daneben.

**Always inspect every page at readable zoom.** OCR can miss text, names without
labels, handwriting, faint print, unusual layouts, and poorly scanned codes.
Check the preview and cover anything missed by hand before sharing. If a redacted
PDF is flattened, keep your original and share only the reviewed copy.

**Prüfe jede Seite bei lesbarer Vergrößerung.** OCR kann Text, nicht
beschriftete Namen, Handschrift, blassen Druck, ungewöhnliche Layouts und
schlecht gescannte Codes übersehen. Prüfe die Vorschau und schwärze
Übersehenes vor dem Teilen von Hand. Wenn das PDF in Bilder umgewandelt wurde,
behalte das Original und teile nur die geprüfte Kopie.

## Documents wanted / Gewünschte Dokumente

Share only the pages that contain relevant usage, dates, units, or totals.
Tick any categories you might be comfortable sharing; you can skip any item.

Teile nur Seiten mit relevanten Verbräuchen, Daten, Einheiten oder Summen.
Kreuze nur an, was du teilen möchtest; jeder Punkt ist freiwillig.

- [ ] Electricity bill / Stromrechnung
- [ ] Gas bill, including volume or kWh / Gasrechnung, auch mit m³ oder kWh
- [ ] Heating-cost statement / Heizkostenabrechnung
- [ ] Fuel receipt or fuel-card statement / Tankbeleg oder Tankkartenabrechnung
- [ ] Rail ticket or booking / Bahnticket oder Buchungsbeleg
- [ ] Flight ticket or booking / Flugticket oder Buchungsbeleg
- [ ] SaaS or software invoice / SaaS- oder Software-Rechnung
- [ ] Cloud or API invoice, including AI API usage / Cloud- oder API-Rechnung,
  einschließlich KI-API-Nutzung
- [ ] Phone or internet invoice / Telefon- oder Internetrechnung

Please exclude personal shopping, medical, payroll, bank statement, tax,
customer, or employee documents. Do not share a ticket or receipt that belongs
to someone else.

Bitte keine privaten Einkaufsbelege, medizinischen Unterlagen, Gehaltsabrechnungen,
Kontoauszüge, Steuerunterlagen oder Belege zu Kund:innen oder Mitarbeitenden
teilen. Teile keine Tickets oder Belege anderer Personen.

## Consent text / Zustimmungstext

This is a student-project consent record, not a legal form or legal advice.
The team should fill in the storage location, people with access, deletion date,
and donation ID before accepting a document. Keep a copy of the choices.

Dies ist eine Zustimmung für ein Studierendenprojekt, kein Rechtsformular und
keine Rechtsberatung. Das Team trägt Speicherort, zugriffsberechtigte Personen,
Löschdatum und Spenden-ID ein, bevor es ein Dokument annimmt. Behalte eine
Kopie deiner Auswahl.

### English

I am choosing to share the redacted document copies I selected above with the
CarbonCrew student project. I understand the project is a course prototype,
not a legal or professional carbon audit. I will not send unredacted documents
or documents belonging to someone else. The project team has told me the local
storage location, who can access the copies, and the planned deletion date.
I can ask the team to delete my donation using the donation ID below. The team
will use the documents only for the project evaluation described to me.

- [ ] I agree to the project team's use of my redacted copies for prototype
  testing and evaluation.
- [ ] Separately, I agree that a de-identified short quote or example may be
  used in a class presentation. I understand the team will review it first.
- [ ] I do **not** agree to use a quote or example in a presentation.

Donation ID: ____________________  
Document categories: ____________________  
Local storage location explained: ____________________  
People with access explained: ____________________  
Planned deletion date: ____________________  
Date and name or chosen contact label: ____________________

### Deutsch

Ich entscheide mich, die oben ausgewählten geschwärzten Dokumentkopien mit
dem studentischen CarbonCrew-Projekt zu teilen. Ich verstehe, dass es sich um
einen Kurs-Prototyp handelt, nicht um eine Rechtsberatung oder professionelle
CO₂-Prüfung. Ich sende keine ungeschwärzten Unterlagen und keine Dokumente
anderer Personen. Das Projektteam hat mir den lokalen Speicherort, die
zugriffsberechtigten Personen und das geplante Löschdatum mitgeteilt. Ich kann
das Team mit der Spenden-ID unten um Löschung bitten. Das Team verwendet die
Dokumente nur für die mir erklärte Projektevaluation.

- [ ] Ich stimme der Verwendung meiner geschwärzten Kopien für Prototyp-Tests
  und Evaluation durch das Projektteam zu.
- [ ] Zusätzlich stimme ich zu, dass ein unkenntlich gemachtes kurzes Zitat
  oder Beispiel in einer Kurs-Präsentation verwendet werden darf. Das Team
  prüft es vorher.
- [ ] Ich stimme der Verwendung eines Zitats oder Beispiels in einer
  Präsentation **nicht** zu.

Spenden-ID: ____________________  
Dokumenttypen: ____________________  
Lokaler Speicherort erklärt: ____________________  
Zugriffsberechtigte Personen erklärt: ____________________  
Geplantes Löschdatum: ____________________  
Datum und Name oder gewählte Kontaktbezeichnung: ____________________

## Deletion request / Löschanfrage

Contact the project coordinator using the contact method agreed at handoff.
Include only your donation ID, not another copy of the document. Ask for the
redacted files and project-derived copies for that donation to be removed. The
team will confirm what it found and removed. If copies have already been placed
in course materials or backups, the team must explain that before collection;
do not accept a donation until the scope is clear.

Kontaktiere die Projektkoordination über den bei der Übergabe vereinbarten
Kontaktweg. Nenne nur deine Spenden-ID, keine weitere Dokumentkopie. Bitte
darum, die geschwärzten Dateien und daraus erstellten Projektkopien zu
entfernen. Das Team bestätigt, was gefunden und entfernt wurde. Falls Kopien
bereits in Kursmaterialien oder Sicherungen liegen könnten, muss das Team dies
vor der Annahme erklären. Teile nichts, solange der Umfang unklar ist.

**Contact / Kontakt:** To be supplied by the project team before accepting
donations.  
**Project description:** student project, not legal advice / Studierendenprojekt,
keine Rechtsberatung.

## Short invitation messages / Kurze Anfragen

### Classmates / Kommiliton:innen

**EN:** We are testing a student climate-data prototype and are looking for
optional, redacted copies of energy or travel documents. Would you be
comfortable sharing one document that belongs to you? Please remove names,
addresses, account details, and booking numbers first. No pressure, and please
do not send anything until we confirm the local handoff and deletion date.

**DE:** Wir testen einen studentischen Klima-Daten-Prototyp und suchen
freiwillige, geschwärzte Energie- oder Reisedokumente. Wäre es für dich in
Ordnung, einen eigenen Beleg zu teilen? Bitte entferne vorher Namen, Adressen,
Kontodaten und Buchungsnummern. Kein Druck: Bitte sende nichts, bevor wir
Übergabe und Löschdatum geklärt haben.

### Friends / Freund:innen

**EN:** I am helping with a university project that checks whether documents
can support a small organization's energy-footprint estimate. If you have a
bill or ticket you are comfortable sharing, a redacted copy would help. Please
only share your own document, and wait until I confirm how we will handle and
delete the local copy. It is completely fine to say no.

**DE:** Ich arbeite an einem Hochschulprojekt, das prüft, ob Dokumente eine
Energie-Bilanz für kleine Organisationen belegen können. Wenn du eine
Rechnung oder ein Ticket hast, das du teilen möchtest, würde eine
geschwärzte Kopie helfen. Bitte teile nur eigene Unterlagen und warte, bis ich
Übergabe und Löschung der lokalen Kopie erklärt habe. Nein zu sagen ist
völlig in Ordnung.
