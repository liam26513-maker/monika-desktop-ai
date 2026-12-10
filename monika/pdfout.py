"""PDFs of the study map / chalkboard, on request: saved in a folder (point it at Google Drive for desktop to sync it)
and optionally mailed to the player. The editable source (.md / .txt) is saved and attached next to the PDF."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

DEFAULTS = {"folder": "", "email_to": "", "smtp_user": ""}   # password: env MONIKA_MAIL_PASSWORD (Gmail app password), never in the config


def make(kind: str, text: str, title: str, folder: Path, day: str) -> tuple[Path, Path]:
    """-> (pdf, editable source). kind is 'mappa' (Markdown) or 'lavagna' (plain text)."""
    from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder / f"{day}-{kind}-{''.join(c if c.isalnum() else '-' for c in title.lower()).strip('-')[:40] or 'studio'}"
    src = stem.with_suffix(".md" if kind == "mappa" else ".txt")
    src.write_text(text, encoding="utf-8")
    doc = QTextDocument()
    doc.setDefaultFont(__import__("PySide6.QtGui", fromlist=["QFont"]).QFont("Segoe UI", 11))
    doc.setMarkdown(text) if kind == "mappa" else doc.setPlainText(text)
    w = QPdfWriter(str(stem.with_suffix(".pdf")))
    w.setPageSize(QPageSize(QPageSize.A4))
    doc.print_(w)
    return stem.with_suffix(".pdf"), src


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
