from __future__ import annotations

import io
import secrets
from collections import OrderedDict
from pathlib import Path

from flask import Flask, abort, render_template, request, send_file, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from pii_redactor import (
    CATEGORIES,
    RedactionError,
    detect_pages,
    extract_pdf_pages,
    extract_docx_paragraphs,
    redact_pdf,
    redact_docx,
    redact_text,
)
from pii_redactor.crypto import EncryptionError, decrypt_original, encrypt_original
from pii_redactor.storage import get_recent_scans, initialize_database, record_scan

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
DATABASE_PATH = INSTANCE_DIR / "scan_history.sqlite3"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOWNLOADS_IN_MEMORY = 8

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + 64 * 1024
app.config["MAX_FORM_MEMORY_SIZE"] = MAX_UPLOAD_BYTES + 1024 * 1024
_downloads: OrderedDict[str, tuple[bytes, str, str]] = OrderedDict()


def _remember_download(data: bytes, filename: str, mime: str) -> str:
    while len(_downloads) >= MAX_DOWNLOADS_IN_MEMORY:
        _downloads.popitem(last=False)
    token = secrets.token_urlsafe(24)
    _downloads[token] = (data, filename, mime)
    return token


def _counts(findings_by_page: list[list[dict]], selected_categories: list[str]) -> dict[str, int]:
    counts = {category: 0 for category in selected_categories}
    for findings in findings_by_page:
        for finding in findings:
            counts[finding["category"]] += 1
    return counts


def _home(
    error: str | None = None,
    status: int = 200,
    selected_categories: list[str] | None = None,
):
    initialize_database(DATABASE_PATH)
    if selected_categories is None:
        selected_categories = CATEGORIES
    return render_template(
        "index.html",
        error=error,
        scans=get_recent_scans(DATABASE_PATH),
        categories=CATEGORIES,
        selected_categories=selected_categories,
        max_upload_mb=MAX_UPLOAD_BYTES // (1024 * 1024),
    ), status


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; "
        "frame-ancestors 'none'; form-action 'self'"
    )
    return response


@app.get("/")
def index():
    return _home()


@app.post("/scan")
def scan():
    initialize_database(DATABASE_PATH)
    submitted_categories = request.form.getlist("categories")
    selected_categories = [
        category for category in CATEGORIES if category in submitted_categories
    ]
    if not selected_categories:
        return _home(
            "Select at least one PII category before scanning.",
            400,
            selected_categories=[],
        )

    uploaded = request.files.get("document")
    if uploaded is None or not uploaded.filename:
        return _home(
            "Choose a PDF, TXT, or DOCX file to scan.",
            400,
            selected_categories=selected_categories,
        )

    extension = Path(uploaded.filename).suffix.lower()
    if extension not in {".pdf", ".txt", ".docx"}:
        return _home(
            "This prototype supports PDF, TXT, and DOCX files only.",
            400,
            selected_categories=selected_categories,
        )

    raw = uploaded.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        return _home(
            f"Files must be {MAX_UPLOAD_BYTES // (1024 * 1024)} MB or smaller.",
            413,
            selected_categories=selected_categories,
        )

    file_type = {".pdf": "PDF", ".txt": "TXT", ".docx": "DOCX"}[extension]
    password = request.form.get("original_password", "")
    password_confirm = request.form.get("original_password_confirm", "")
    if password or password_confirm:
        if len(password) < 12:
            return _home(
                "For a protected original, use a passphrase with at least 12 characters.",
                400,
                selected_categories=selected_categories,
            )
        if password != password_confirm:
            return _home(
                "The two protection passphrases do not match.",
                400,
                selected_categories=selected_categories,
            )
    counts = {category: 0 for category in selected_categories}
    try:
        if file_type == "PDF":
            pages = extract_pdf_pages(raw)
        elif file_type == "DOCX":
            pages = extract_docx_paragraphs(raw)
        else:
            try:
                pages = [raw.decode("utf-8-sig")]
            except UnicodeDecodeError:
                return _home(
                    "The TXT file must use UTF-8 text encoding.",
                    400,
                    selected_categories=selected_categories,
                )

        findings_by_page = detect_pages(pages, selected_categories)
        counts = _counts(findings_by_page, selected_categories)
        if file_type == "PDF":
            protected = redact_pdf(raw, pages, findings_by_page)
        elif file_type == "DOCX":
            protected = redact_docx(raw, pages, findings_by_page)
        else:
            protected = redact_text(pages[0], findings_by_page[0]).encode("utf-8")

        output_mime = {
            "PDF": "application/pdf",
            "TXT": "text/plain; charset=utf-8",
            "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }[file_type]
        token = _remember_download(protected, f"redacted_document{extension}", output_mime)
        encrypted_url = None
        if password:
            encrypted = encrypt_original(raw, extension, password)
            encrypted_token = _remember_download(
                encrypted,
                "protected_original.pii.enc",
                "application/octet-stream",
            )
            encrypted_url = url_for("download", token=encrypted_token)
        record_scan(
            DATABASE_PATH,
            file_type=file_type,
            category_counts=counts,
            redaction_status="Verified",
        )
        return render_template(
            "result.html",
            counts=counts,
            total=sum(counts.values()),
            file_type=file_type,
            selected_categories=selected_categories,
            all_categories=CATEGORIES,
            full_scope=len(selected_categories) == len(CATEGORIES),
            download_url=url_for("download", token=token),
            encrypted_download_url=encrypted_url,
            status="Redaction verified",
        )
    except RedactionError as exc:
        record_scan(
            DATABASE_PATH,
            file_type=file_type,
            category_counts=counts,
            redaction_status="Failed verification",
        )
        return _home(str(exc), 422, selected_categories=selected_categories)
    except Exception:
        record_scan(
            DATABASE_PATH,
            file_type=file_type,
            category_counts=counts,
            redaction_status="Processing failed",
        )
        return _home(
            "The document could not be processed. Check that the PDF contains selectable "
            "text or that the DOCX is a valid Word document, then try again. No output was made available.",
            422,
            selected_categories=selected_categories,
        )


@app.get("/download/<token>")
def download(token: str):
    item = _downloads.get(token)
    if item is None:
        abort(404)
    data, name, mime = item
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name=name,
        mimetype=mime,
        max_age=0,
    )


@app.post("/decrypt")
def decrypt_download():
    uploaded = request.files.get("encrypted_document")
    password = request.form.get("unlock_passphrase", "")
    if uploaded is None or not uploaded.filename:
        return _home("Choose a PII Shield .pii.enc file to unlock.", 400)
    if not password:
        return _home("Enter the passphrase used to protect this file.", 400)
    if Path(uploaded.filename).suffix.lower() != ".enc":
        return _home("Choose a PII Shield encrypted .enc file.", 400)
    envelope = uploaded.read(MAX_UPLOAD_BYTES + 1024)
    if len(envelope) > MAX_UPLOAD_BYTES + 1024:
        return _home("The encrypted file is too large to unlock.", 413)
    try:
        original, extension = decrypt_original(envelope, password)
    except EncryptionError as exc:
        return _home(str(exc), 400)
    names = {".pdf": "unlocked_original.pdf", ".txt": "unlocked_original.txt", ".docx": "unlocked_original.docx"}
    mime_types = {
        ".pdf": "application/pdf",
        ".txt": "text/plain; charset=utf-8",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    return send_file(
        io.BytesIO(original), as_attachment=True, download_name=names[extension],
        mimetype=mime_types[extension], max_age=0,
    )


@app.errorhandler(RequestEntityTooLarge)
def too_large(_error):
    return _home(f"Files must be {MAX_UPLOAD_BYTES // (1024 * 1024)} MB or smaller.", 413)


if __name__ == "__main__":
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    initialize_database(DATABASE_PATH)
    print("Local dashboard: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
