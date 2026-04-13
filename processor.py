"""
processor.py
Verwerkt PDF, DOCX, MSG, EML:
1. Tekst extraheren (direct of via OCR)
2. Anonimiseren (spaCy NER + regex)
3. Output als PDF via ReportLab
"""

from __future__ import annotations
import io
import re
from typing import Optional

# ReportLab
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable

# PyMuPDF
import fitz

# python-docx
from docx import Document as DocxDocument

# pdf2image + pytesseract voor OCR
from pdf2image import convert_from_bytes
import pytesseract

# extract-msg
import extract_msg

# PIL
from PIL import Image as PILImage

PAGE_W = A4[0] - 5 * cm

# ── spaCy laden (optioneel) ───────────────────────────────────────────────────

_nlp = None

def _get_nlp():
    global _nlp
    if _nlp is None:
        try:
            import spacy
            _nlp = spacy.load("nl_core_news_sm")
        except Exception:
            _nlp = False  # niet beschikbaar
    return _nlp if _nlp is not False else None


# ── Anonimisering ─────────────────────────────────────────────────────────────

# Regex patronen
_REGEX_PATTERNS = [
    # IBAN
    (re.compile(r'\b[A-Z]{2}\d{2}[A-Z0-9]{4}\d{7}([A-Z0-9]?){0,16}\b'), '[IBAN]'),
    # BSN (9 cijfers)
    (re.compile(r'\b\d{9}\b'), '[BSN]'),
    # E-mailadressen
    (re.compile(r'\b[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}\b'), '[EMAIL]'),
    # Telefoonnummers (NL)
    (re.compile(r'(\+31|0031|0)[\s.\-]?[1-9][\d\s.\-]{6,12}\d'), '[TELEFOON]'),
    # Postcodes
    (re.compile(r'\b\d{4}\s?[A-Z]{2}\b'), '[POSTCODE]'),
    # Datums (diverse formaten)
    (re.compile(r'\b\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}\b'), '[DATUM]'),
]

# spaCy label → placeholder
_LABEL_MAP = {
    'PER': '[PERSOON]',
    'PERSON': '[PERSOON]',
    'ORG': '[ORGANISATIE]',
    'GPE': '[LOCATIE]',
    'LOC': '[LOCATIE]',
    'FAC': '[LOCATIE]',
    'NORP': '[ORGANISATIE]',
}


def anonymize(text: str) -> tuple[str, dict[str, int]]:
    """
    Anonimiseert tekst. Geeft terug: (geanonimiseerde tekst, tellijst van vervangingen).
    """
    stats: dict[str, int] = {}

    # 1. spaCy NER (namen, organisaties, locaties)
    nlp = _get_nlp()
    if nlp:
        doc = nlp(text)
        # Van achter naar voren vervangen om offsets intact te houden
        spans = sorted(doc.ents, key=lambda e: e.start_char, reverse=True)
        for ent in spans:
            placeholder = _LABEL_MAP.get(ent.label_)
            if placeholder:
                text = text[:ent.start_char] + placeholder + text[ent.end_char:]
                stats[placeholder] = stats.get(placeholder, 0) + 1

    # 2. Regex patronen
    for pattern, placeholder in _REGEX_PATTERNS:
        matches = pattern.findall(text)
        if matches:
            count = len(pattern.findall(text))
            text = pattern.sub(placeholder, text)
            stats[placeholder] = stats.get(placeholder, 0) + count

    return text, stats


# ── Tekst extraheren ──────────────────────────────────────────────────────────

def _pdf_has_text(pdf_bytes: bytes) -> bool:
    """Controleer of PDF al een tekstlaag heeft."""
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        for page in doc:
            if page.get_text("text").strip():
                doc.close()
                return True
        doc.close()
    except Exception:
        pass
    return False


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extraheer tekst uit PDF: direct als mogelijk, anders OCR."""
    if _pdf_has_text(pdf_bytes):
        # Directe tekstextractie
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        pages = []
        for i, page in enumerate(doc):
            pages.append(f"[Pagina {i+1}]\n{page.get_text('text')}")
        doc.close()
        return "\n\n".join(pages)
    else:
        # OCR
        images = convert_from_bytes(pdf_bytes, dpi=300)
        pages = []
        for i, img in enumerate(images):
            text = pytesseract.image_to_string(img, lang="nld")
            pages.append(f"[Pagina {i+1}]\n{text}")
        return "\n\n".join(pages)


def extract_text_from_docx(docx_bytes: bytes) -> str:
    """Extraheer tekst uit DOCX."""
    doc = DocxDocument(io.BytesIO(docx_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def extract_text_from_msg(msg_bytes: bytes, depth: int = 0) -> str:
    """Extraheer tekst uit MSG inclusief geneste e-mails."""
    buf = io.BytesIO(msg_bytes)
    msg = extract_msg.openMsg(buf)

    lines = []
    lines.append(f"Onderwerp : {msg.subject or ''}")
    lines.append(f"Van       : {msg.sender or ''}")
    lines.append(f"Aan       : {msg.to or ''}")
    if msg.cc:
        lines.append(f"CC        : {msg.cc}")
    lines.append(f"Datum     : {msg.date or ''}")
    lines.append("-" * 60)
    lines.append(msg.body or "")

    for att in msg.attachments:
        filename = str(att.longFilename or att.shortFilename or att.name or "bijlage")
        ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        try:
            att_data = att.data if isinstance(att.data, bytes) else bytes(att.data)
        except Exception:
            continue
        if not att_data:
            continue

        if ext == "msg" and depth < 3:
            lines.append(f"\n[Bijgevoegde e-mail: {filename}]")
            lines.append(extract_text_from_msg(att_data, depth + 1))
        elif ext == "eml" and depth < 3:
            lines.append(f"\n[Bijgevoegde e-mail: {filename}]")
            lines.append(extract_text_from_eml(att_data, depth + 1))
        elif ext == "pdf":
            lines.append(f"\n[Bijlage PDF: {filename}]")
            lines.append(extract_text_from_pdf(att_data))
        elif ext in ("docx", "doc"):
            if ext == "docx":
                lines.append(f"\n[Bijlage Word: {filename}]")
                try:
                    lines.append(extract_text_from_docx(att_data))
                except Exception:
                    lines.append("[Kon bijlage niet lezen]")
        else:
            lines.append(f"\n[Bijlage: {filename} — niet verwerkt]")

    msg.close()
    return "\n".join(lines)


def extract_text_from_eml(eml_bytes: bytes, depth: int = 0) -> str:
    """Extraheer tekst uit EML."""
    import email as emaillib
    from email import policy

    msg = emaillib.message_from_bytes(eml_bytes, policy=policy.default)
    lines = []
    lines.append(f"Onderwerp : {msg.get('Subject', '')}")
    lines.append(f"Van       : {msg.get('From', '')}")
    lines.append(f"Aan       : {msg.get('To', '')}")
    if msg.get('Cc'):
        lines.append(f"CC        : {msg.get('Cc', '')}")
    lines.append(f"Datum     : {msg.get('Date', '')}")
    lines.append("-" * 60)

    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            cd = str(part.get("Content-Disposition", ""))
            filename = part.get_filename() or ""
            if ct == "text/plain" and "attachment" not in cd and not filename:
                lines.append(part.get_content() or "")
    else:
        lines.append(msg.get_content() or "")

    return "\n".join(lines)


# ── PDF bouwen ────────────────────────────────────────────────────────────────

def _rl_escape(text: str) -> str:
    return (text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _build_styles():
    base = getSampleStyleSheet()
    title = ParagraphStyle("doc_title", parent=base["Normal"],
        fontName="Helvetica-Bold", fontSize=12,
        textColor=colors.HexColor("#1a1a2e"), spaceAfter=6)
    meta = ParagraphStyle("doc_meta", parent=base["Normal"],
        fontName="Helvetica", fontSize=8,
        textColor=colors.HexColor("#666666"), spaceAfter=2)
    body = ParagraphStyle("doc_body", parent=base["Normal"],
        fontName="Helvetica", fontSize=10, leading=15,
        textColor=colors.HexColor("#1a1a1a"), spaceAfter=4)
    stats = ParagraphStyle("doc_stats", parent=base["Normal"],
        fontName="Helvetica-Oblique", fontSize=8,
        textColor=colors.HexColor("#4f8ef7"), spaceAfter=2)
    return title, meta, body, stats


def build_pdf(title_text: str, source_label: str, anon_text: str,
              stats: dict[str, int]) -> bytes:
    """Bouw een geanonimiseerde PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
        leftMargin=2.5*cm, rightMargin=2.5*cm,
        topMargin=2.5*cm, bottomMargin=2.5*cm)

    title_s, meta_s, body_s, stats_s = _build_styles()
    story = []

    # Titel + meta
    story.append(Paragraph(_rl_escape(title_text), title_s))
    story.append(Paragraph(f"Bron: {_rl_escape(source_label)}", meta_s))

    # Statistieken
    if stats:
        total = sum(stats.values())
        detail = ", ".join(f"{k}: {v}x" for k, v in sorted(stats.items()))
        story.append(Paragraph(
            f"Anonimisering: {total} vervanging(en) — {detail}", stats_s))

    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=0.5,
        color=colors.HexColor("#cccccc")))
    story.append(Spacer(1, 0.3*cm))

    # Body tekst
    for line in anon_text.splitlines():
        stripped = line.strip()
        if stripped:
            story.append(Paragraph(_rl_escape(stripped), body_s))
        else:
            story.append(Spacer(1, 0.2*cm))

    doc.build(story)
    return buf.getvalue()


# ── Hoofd-verwerking ──────────────────────────────────────────────────────────

def process_file(filename: str, file_bytes: bytes) -> tuple[str, bytes, dict[str, int]]:
    """
    Verwerk één bestand.
    Geeft terug: (output_filename, pdf_bytes, stats)
    """
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "pdf":
        raw_text = extract_text_from_pdf(file_bytes)
        source_label = "PDF"
    elif ext == "docx":
        raw_text = extract_text_from_docx(file_bytes)
        source_label = "Word"
    elif ext == "msg":
        raw_text = extract_text_from_msg(file_bytes)
        source_label = "Outlook e-mail"
    elif ext == "eml":
        raw_text = extract_text_from_eml(file_bytes)
        source_label = "E-mail"
    else:
        raise ValueError(f"Bestandstype .{ext} wordt niet ondersteund")

    anon_text, stats = anonymize(raw_text)
    base_name = filename.rsplit(".", 1)[0]
    out_filename = f"{base_name}_anoniem.pdf"
    pdf_bytes = build_pdf(
        title_text=f"Geanonimiseerd document: {filename}",
        source_label=source_label,
        anon_text=anon_text,
        stats=stats,
    )
    return out_filename, pdf_bytes, stats
