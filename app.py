import streamlit as st
import io
import zipfile
from processor import process_file, _get_nlp

st.set_page_config(page_title="Document Anonimiseerder", page_icon="🔒", layout="centered")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@300;400;500;600&display=swap');
html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }
.stApp { background-color: #0f1117; color: #e8e8e8; }
.app-header { background: linear-gradient(135deg,#1a1f2e 0%,#0f1117 100%); border:1px solid #2a3040; border-left:4px solid #4f8ef7; border-radius:6px; padding:1.8rem 2.5rem; margin-bottom:2rem; }
.app-header h1 { font-family:'IBM Plex Mono',monospace; font-size:1.7rem; font-weight:600; color:#fff; margin:0 0 0.3rem 0; }
.app-header p { color:#7a8499; font-size:0.88rem; margin:0; }
.section-label { font-family:'IBM Plex Mono',monospace; font-size:0.68rem; font-weight:600; letter-spacing:0.15em; text-transform:uppercase; color:#3d4a60; margin:1.5rem 0 0.5rem 0; display:flex; align-items:center; gap:0.6rem; }
.section-label::after { content:''; flex:1; height:1px; background:#2a3040; }
.file-row { display:flex; align-items:center; gap:0.75rem; background:#1a1f2e; border:1px solid #2a3040; border-radius:6px; padding:0.65rem 1rem; font-size:0.85rem; margin-bottom:0.35rem; }
.file-icon { font-size:1.1rem; }
.file-name { color:#e8e8e8; flex:1; font-family:'IBM Plex Mono',monospace; font-size:0.8rem; }
.file-size { color:#4f8ef7; font-family:'IBM Plex Mono',monospace; font-size:0.75rem; min-width:60px; text-align:right; }
.file-stats { color:#7a8499; font-family:'IBM Plex Mono',monospace; font-size:0.72rem; margin-top:0.2rem; }
.status-ok { color:#4caf7d; }
.status-err { color:#e05c5c; }
.info-card { background:#1a1f2e; border:1px solid #2a3040; border-radius:6px; padding:1rem 1.25rem; margin:0.75rem 0; font-size:0.83rem; color:#7a8499; }
.spacy-badge { display:inline-block; background:#0d2137; border:1px solid #1e4a7a; color:#7ab4ff; font-family:'IBM Plex Mono',monospace; font-size:0.7rem; padding:0.15rem 0.6rem; border-radius:3px; }
.zip-bar { background:#0d2137; border:1px solid #1e4a7a; border-radius:6px; padding:0.75rem 1rem; margin:0.75rem 0; font-size:0.83rem; color:#7ab4ff; font-family:'IBM Plex Mono',monospace; }
[data-testid="stDownloadButton"] button { background:#1e3a5f !important; color:#7ab4ff !important; border:1px solid #2a5080 !important; font-family:'IBM Plex Mono',monospace !important; font-size:0.78rem !important; border-radius:5px !important; padding:0.4rem 1rem !important; width:100%; }
[data-testid="stDownloadButton"] button:hover { background:#264a73 !important; }
[data-testid="stButton"] button { background:#4f8ef7 !important; color:#fff !important; border:none !important; font-family:'IBM Plex Mono',monospace !important; font-size:0.82rem !important; font-weight:600 !important; border-radius:6px !important; }
#MainMenu, footer, header { visibility:hidden; }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="app-header">
    <h1>🔒 Document Anonimiseerder</h1>
    <p>Upload documenten → persoonsgegevens worden verwijderd → download geanonimiseerde PDF's</p>
</div>
""", unsafe_allow_html=True)

# ── spaCy status ──────────────────────────────────────────────────────────────
nlp_available = _get_nlp() is not None
if nlp_available:
    st.markdown('<span class="spacy-badge">✓ NLP naamherkenning actief (spaCy nl)</span>', unsafe_allow_html=True)
else:
    st.markdown('<span class="spacy-badge" style="border-color:#555;color:#7a8499;">⚠ NLP niet beschikbaar — alleen regex anonimisering</span>', unsafe_allow_html=True)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_size(n):
    if n < 1024: return f"{n} B"
    elif n < 1024*1024: return f"{n/1024:.1f} KB"
    else: return f"{n/(1024*1024):.1f} MB"

def _file_icon(filename):
    ext = filename.lower().rsplit(".",1)[-1] if "." in filename else ""
    return {"pdf":"📄","docx":"📝","doc":"📝","msg":"📧","eml":"📧"}.get(ext,"📎")

def _build_zip(items):
    buf = io.BytesIO()
    seen = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, data in items:
            key = fname
            if key in seen:
                seen[key] += 1
                base, _, ext = fname.rpartition(".")
                fname = f"{base}_{seen[key]}.{ext}" if ext else f"{fname}_{seen[key]}"
            else:
                seen[key] = 0
            zf.writestr(fname, data)
    return buf.getvalue()

# ── Upload ────────────────────────────────────────────────────────────────────
st.markdown('<span class="section-label">Documenten uploaden</span>', unsafe_allow_html=True)
uploaded_files = st.file_uploader(
    "upload",
    type=["pdf", "docx", "msg", "eml"],
    accept_multiple_files=True,
    label_visibility="collapsed",
    help="Ondersteund: PDF, Word (.docx), Outlook (.msg), E-mail (.eml)",
)

if uploaded_files:
    if st.button("▶  Verwerk alle documenten"):
        st.session_state["results"] = []
        st.session_state["errors"] = []

        progress = st.progress(0, text="Bezig…")
        n = len(uploaded_files)

        for i, f in enumerate(uploaded_files):
            progress.progress((i) / n, text=f"Verwerken: {f.name}")
            try:
                out_fname, pdf_bytes, stats = process_file(f.name, f.read())
                st.session_state["results"].append({
                    "original": f.name,
                    "out_fname": out_fname,
                    "pdf_bytes": pdf_bytes,
                    "stats": stats,
                    "size": len(pdf_bytes),
                })
            except Exception as e:
                st.session_state["errors"].append({"filename": f.name, "error": str(e)})

        progress.progress(1.0, text="Klaar ✓")

# ── Resultaten ────────────────────────────────────────────────────────────────
results = st.session_state.get("results", [])
errors = st.session_state.get("errors", [])

if results or errors:
    st.markdown('<span class="section-label">Resultaten</span>', unsafe_allow_html=True)

    selected_flags = []

    for i, r in enumerate(results):
        total_repl = sum(r["stats"].values())
        detail = " · ".join(f"{k} {v}x" for k, v in sorted(r["stats"].items())) or "geen vervangingen"

        col_chk, col_info, col_dl = st.columns([0.5, 4, 1.5])
        with col_chk:
            chk = st.checkbox("", value=True, key=f"chk_{i}", label_visibility="collapsed")
            selected_flags.append(chk)
        with col_info:
            icon = _file_icon(r["original"])
            st.markdown(f"""
            <div class="file-row">
                <span class="file-icon">{icon}</span>
                <span>
                    <span class="file-name">{r["out_fname"]}</span><br>
                    <span class="file-stats">
                        <span class="status-ok">✓</span>
                        {total_repl} vervanging(en) — {detail} · {_fmt_size(r["size"])}
                    </span>
                </span>
            </div>
            """, unsafe_allow_html=True)
        with col_dl:
            st.download_button(
                "⬇",
                data=r["pdf_bytes"],
                file_name=r["out_fname"],
                mime="application/pdf",
                key=f"dl_{i}",
            )

    for err in errors:
        st.markdown(f"""
        <div class="file-row">
            <span class="file-icon">⚠️</span>
            <span>
                <span class="file-name">{err["filename"]}</span><br>
                <span class="file-stats"><span class="status-err">✗ Fout:</span> {err["error"]}</span>
            </span>
        </div>
        """, unsafe_allow_html=True)

    # ── ZIP download ──────────────────────────────────────────────────────────
    selected = [(r["out_fname"], r["pdf_bytes"]) for r, chk in zip(results, selected_flags) if chk]
    n_sel = len(selected)

    st.markdown("<br>", unsafe_allow_html=True)

    if n_sel > 0:
        total_bytes = sum(len(d) for _, d in selected)
        zip_data = _build_zip(selected)

        col_a, col_b = st.columns([3, 1])
        with col_a:
            st.markdown(f'<div class="zip-bar">🗜️ &nbsp; {n_sel} van {len(results)} document(en) geselecteerd &nbsp;·&nbsp; {_fmt_size(total_bytes)} totaal</div>', unsafe_allow_html=True)
        with col_b:
            st.download_button(
                "⬇  ZIP",
                data=zip_data,
                file_name="anonieme_documenten.zip",
                mime="application/zip",
                key="dl_zip",
            )

        st.markdown("""
        <div class="info-card" style="font-size:0.78rem;">
            💡 <b>Tip voor claude.ai:</b> ZIP uitpakken → alle PDF's selecteren → in één keer slepen naar claude.ai.
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown('<div class="info-card">Selecteer minimaal één document voor de ZIP.</div>', unsafe_allow_html=True)

else:
    if not uploaded_files:
        st.markdown('<div class="info-card" style="text-align:center;padding:2rem;color:#3d4a60;">Upload één of meer documenten om te beginnen</div>', unsafe_allow_html=True)
