"""PDFs of the study map / chalkboard, on request: saved in a folder (point it at Google Drive for desktop to sync it)
and optionally mailed to the player. The editable Word copy (.docx) is saved and attached next to the PDF."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

DEFAULTS = {"folder": "", "email_to": "", "smtp_user": "", "whatsapp_phone": ""}   # whatsapp_phone: your own number with country code, to open your chat directly   # password: env MONIKA_MAIL_PASSWORD (Gmail app password), never in the config


def make(kind: str, text: str, title: str, folder: Path, day: str) -> tuple[Path, Path]:
    """-> (pdf, editable .docx). kind is 'mappa' (Markdown) or 'lavagna' (plain text)."""
    from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder / f"{day}-{kind}-{''.join(c if c.isalnum() else '-' for c in title.lower()).strip('-')[:40] or 'studio'}"
    src = stem.with_suffix(".docx")
    _docx(text, kind == "mappa", src)
    doc = QTextDocument()
    doc.setDefaultFont(__import__("PySide6.QtGui", fromlist=["QFont"]).QFont("Segoe UI", 11))
    doc.setMarkdown(text) if kind == "mappa" else doc.setPlainText(text)
    w = QPdfWriter(str(stem.with_suffix(".pdf")))
    w.setPageSize(QPageSize(QPageSize.A4))
    doc.print_(w)
    return stem.with_suffix(".pdf"), src


def _docx(text: str, markdown: bool, path: Path) -> None:
    """A Word document (opens in Word / Google Docs) with headings, bullets and **bold** kept."""
    import re
    from docx import Document
    d = Document()
    for line in text.splitlines():
        m = re.match(r"(#{1,4})\s+(.*)", line) if markdown else None
        if m:
            d.add_heading(m[2].replace("**", ""), len(m[1]))
            continue
        b = re.match(r"\s*[-*]\s+(.*)", line) if markdown else None
        p = d.add_paragraph(b[1] if b else line, style="List Bullet" if b else None)
        if markdown and "**" in p.text:
            parts = re.split(r"\*\*(.+?)\*\*", p.text)
            for r in list(p.runs):
                r._r.getparent().remove(r._r)
            for i, part in enumerate(parts):
                p.add_run(part).bold = i % 2 == 1
    d.save(str(path))


def mail(files: list[Path], cfg: dict) -> str:
    """-> '' if sent, else the reason it was not (so she can say it)."""
    to, user, pw = cfg.get("email_to"), cfg.get("smtp_user") or cfg.get("email_to"), os.environ.get("MONIKA_MAIL_PASSWORD")
    if not (to and pw):
        return "mancano l'indirizzo email nelle impostazioni o la password per app di Gmail nel file .env"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, to, "Studio con Monika: " + files[0].stem
    msg.set_content("In allegato la mappa o la lavagna, come richiesto. — Monika")
    for f in files:
        msg.add_attachment(f.read_bytes(), maintype="application", subtype="octet-stream", filename=f.name)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
            s.login(user, pw)
            s.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        return f"l'invio non è riuscito ({type(e).__name__})"
    return ""


def whatsapp(files: list[Path], cfg: dict) -> None:
    """No login or API: copy the files to the clipboard and open WhatsApp Web (the player's own chat, if a number is set);
    one Ctrl+V and Enter there sends them."""
    import subprocess
    import webbrowser
    paths = ",".join("'" + str(f).replace("'", "''") + "'" for f in files)
    subprocess.run(["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Path {paths}"], creationflags=0x08000000, timeout=20)
    phone = "".join(c for c in str(cfg.get("whatsapp_phone", "")) if c.isdigit())
    webbrowser.open(f"https://web.whatsapp.com/send?phone={phone}" if phone else "https://web.whatsapp.com/")


def intent(text: str) -> tuple[str, str] | None:
    """Recognise "mandami la mappa su WhatsApp" locally, so it never depends on the model remembering a hidden tag.
    -> (what, via) or None. A bare "mandamela" means the map, on WhatsApp."""
    import re
    t = text.lower()
    send = re.search(r"\b(pdf|docx?|word|documento|whatsapp|e-?mail|mail)\b|\b(mandam|inviam|spediscim|salva)\w*", t)
    if not send or not re.search(r"\b(mappa|lavagna|pdf|documento|mandamel[ao]|inviamel[ao])\b", t):
        return None
    via = "whatsapp" if "whatsapp" in t else "email" if re.search(r"e-?mail|\bmail\b", t) else "whatsapp" if re.search(r"mandam|inviam", t) else ""
    return ("lavagna" if "lavagna" in t else "mappa"), via
