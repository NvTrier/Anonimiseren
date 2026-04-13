# Document Anonimiseerder

Streamlit-app die documenten verwerkt en persoonsgegevens verwijdert.

## Functionaliteit

- **PDF** — leesbaar: tekst direct extraheren. Ingescand: OCR via Tesseract
- **Word (.docx)** — tekst extraheren
- **Outlook (.msg)** — e-mail + bijlagen verwerken (recursief)
- **E-mail (.eml)** — tekst extraheren

Anonimisering via spaCy (namen, organisaties, locaties) + regex (BSN, IBAN, e-mail, telefoon, postcode).

Output: geanonimiseerde PDF per document, individueel of als ZIP.

## Lokaal draaien

```bash
# Systeempakketten (Ubuntu/Debian)
sudo apt-get install tesseract-ocr tesseract-ocr-nld poppler-utils

pip install -r requirements.txt
streamlit run app.py
```

## Deployment Streamlit Cloud

1. Push naar GitHub
2. Koppel op share.streamlit.io
3. Hoofdbestand: `app.py`
4. `packages.txt` en `requirements.txt` worden automatisch verwerkt

## Wat wordt geanonimiseerd

| Type | Placeholder |
|------|------------|
| Persoonsnamen (spaCy) | `[PERSOON]` |
| Organisaties (spaCy) | `[ORGANISATIE]` |
| Locaties (spaCy) | `[LOCATIE]` |
| BSN | `[BSN]` |
| IBAN | `[IBAN]` |
| E-mailadressen | `[EMAIL]` |
| Telefoonnummers | `[TELEFOON]` |
| Postcodes | `[POSTCODE]` |
| Datums | `[DATUM]` |
