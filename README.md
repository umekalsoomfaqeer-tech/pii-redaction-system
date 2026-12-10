# Automated PII Detection and Secure Document Redaction System

A local information-security prototype for detecting and securely redacting core PII from selectable-text PDF, UTF-8 TXT, and editable DOCX files.

## Proposal requirements covered

- Core PII: names, email addresses, phone numbers, Pakistan CNIC numbers, and dates of birth.
- Hybrid analysis: regular-expression recognizers plus Microsoft Presidio and spaCy named-entity recognition.
- Secure output: PDF redactions are applied to document text, DOCX and TXT text are redacted, and each output is reopened or checked to verify detected text is no longer extractable.
- Optional protected original: users may create an AES-256-GCM encrypted copy of the original with a passphrase-derived key (PBKDF2-HMAC-SHA256, 600,000 iterations). The file can be unlocked locally from the dashboard. PII Shield cannot recover lost passphrases.
- Dashboard: category counts, redaction status, and recent scan history.
- Selective scan scope: users can select any one or more PII categories; all five are selected by default. Reports and history show the categories included.
- SQLite: stores timestamp, file type, PII counts, and status only. It does not store uploaded documents, filenames, or detected values.
- Scope: selectable text in PDF, UTF-8 TXT, and DOCX body paragraphs, tables, headers, and footers. Images embedded in PDFs or DOCX files are not scanned because OCR is out of scope. Redacting text in a DOCX paragraph can simplify its run-level formatting.

## Run locally on Windows

    py -m venv .venv
    .\\.venv\\Scripts\\Activate.ps1
    python -m pip install --upgrade pip setuptools wheel
    python -m pip install -r requirements.txt
    python -m spacy download en_core_web_lg
    python app.py

Open http://127.0.0.1:5000 in a browser. The server binds to the local computer only. Install the updated `python-docx` dependency with `python -m pip install -r requirements.txt` before starting the updated app.

## Review note

Automated detection can miss PII or flag non-sensitive text. Always review the protected document before sharing it. Date detection is limited to dates near birth-related context such as “DOB” or “date of birth”. This prototype is for project demonstration and evaluation, not a guarantee of regulatory compliance.

The normal “protected” download is the redacted copy. The optional encrypted-original download intentionally preserves all original content and must be handled as confidential. The encrypted `.pii.enc` file is a PII Shield container; unlock it through this app with the same passphrase. Keep the passphrase separate from the file.

