# Final Report Evidence Checklist

Use synthetic documents for screenshots. Do not put real people's personal information in the repository, screenshots, or report.

## Proposal requirements

- [ ] Screenshot of the project dashboard before scanning
- [ ] Screenshot of a scan report showing counts for name, email, phone, CNIC, and date of birth
- [ ] Screenshot of the protected TXT output showing redaction markers
- [ ] Screenshot of a DOCX scan report and redacted DOCX opened in Word
- [ ] Screenshot of optional encrypted-original download and successful local unlock (use synthetic data and a disposable passphrase)
- [ ] Evidence that a wrong passphrase is rejected and does not produce an output file
- [ ] Screenshot of a PDF scan report and the redacted PDF opened in a viewer
- [ ] Evidence that detected text cannot be extracted from the redacted PDF (the application must show “Redaction verified” after reopening it)
- [ ] Screenshot of scan history with file type, time, counts, and redaction status
- [ ] Screenshot of SQLite rows/schema showing metadata fields only; avoid showing any raw PII
- [ ] Table comparing expected and detected results by PII category
- [ ] Record false positives, missed items, and limitations, including image-only PDFs/OCR

## Environment and implementation

- [ ] Python version and active virtual environment
- [ ] Successful dependency installation and spaCy model download
- [ ] Repository structure and GitHub commit history
- [ ] Short explanation of regex recognizers, Presidio, spaCy NER, PyMuPDF redaction, Flask dashboard, and SQLite metadata

## Evaluation notes

For each test document, record the known number of each PII category, the number detected, false positives, and whether redaction verification passed. Use a consistent set of synthetic examples and report the observed results rather than claiming perfect accuracy.

## Results captured so far

| Sample | Expected categories | Detected counts | Redaction verification | Interpretation |
|---|---|---|---|---|
| Synthetic TXT sample 1 | One each: name, email, phone, CNIC, date of birth | One each (5 total) | Passed | All five categories were detected in this sample. This single sample is an initial demonstration, not a full accuracy evaluation. |
| Synthetic DOCX sample | One each: name, email, phone, CNIC, date of birth | Name: 2; each other category: 1 (6 total) | Passed | The document contains one full name phrase. spaCy reported two name spans, while the output redacted the name field. Report the observed count and note the name segmentation; do not claim a perfect one-to-one count. |
| Synthetic PDF sample | One each: name, email, phone, CNIC, date of birth | One each (5 total) | Passed | Screenshot evidence shows the redacted PDF was generated and verified by reopening it. |
| Synthetic TXT, Email-only scope | Email address only selected | Email address: 1 (1 total) | Passed | The report listed only the selected category. |

Screenshot evidence also shows: an incorrect encryption passphrase was rejected; the correct passphrase produced an unlocked synthetic DOCX; and an intentionally invalid DOCX received a recoverable error message. These are demonstration checks, not a load or concurrency stress test.

## Additional evidence for selectable scan scope and responsive layout

- [ ] Screenshot of the category selector with all five categories selected by default
- [ ] Screenshot of a scan limited to one selected category, with the report naming only that category
- [ ] Screenshot showing the warning that unchecked categories are not scanned or redacted
- [ ] Desktop, tablet, and phone layout screenshots showing readable navigation, upload controls, and history

## Full screenshot sequence

Save screenshots in `docs/evidence/screenshots/` using these filenames. Capture only synthetic test content. Keep passphrases, personal account details, and real documents out of screenshots.

### System setup and project

- [ ] `01-dashboard-desktop.png` — dashboard at the top before a scan; show product name, upload card, and local-processing message.
- [ ] `02-upload-and-scope.png` — upload controls, accepted PDF/TXT/DOCX types, five selected categories, and optional encrypted-original choice.
- [ ] `03-project-files.png` — VS Code Explorer showing the source folders and sample data; close unrelated folders/tabs.
- [ ] `04-python-environment.png` — terminal showing the active `.venv` and Python version, with no usernames or secrets beyond the local project path.
- [ ] `05-dependencies.png` — terminal confirming the required libraries and spaCy model are installed.
- [ ] `06-github-history.png` — repository page or GitHub Desktop history after project changes have been committed; hide account details if desired.

### Functional scan evidence

- [ ] `07-docx-scan-report.png` — successful DOCX report with category counts and “Redaction verified”.
- [ ] `08-docx-redacted-output.png` — redacted synthetic DOCX opened in Word/WPS; show `[REDACTED]` markers.
- [ ] `09-txt-scan-report.png` — TXT report showing expected category counts.
- [ ] `10-txt-redacted-output.png` — downloaded synthetic TXT showing redaction markers.
- [ ] `11-pdf-scan-report.png` — successful text-based PDF report and verification status.
- [ ] `12-pdf-redacted-output.png` — downloaded redacted PDF opened in a viewer.
- [ ] `13-selective-category-report.png` — scan with only one category selected; report should show that scan scope.
- [ ] `14-scan-history.png` — dashboard history with timestamps, types, counts, and statuses; no filenames or PII values should appear.
- [ ] `15-sqlite-metadata-only.png` — database schema and sample rows showing metadata fields only; do not show document content or detected values.

### Encryption and recovery

- [ ] `16-encrypted-download.png` — scan report offering the encrypted-original download; do not show or capture the passphrase.
- [ ] `17-wrong-passphrase-rejected.png` — wrong-passphrase attempt showing a clear rejection and no downloaded original; ensure the password is masked and not visible.
- [ ] `18-original-unlocked.png` — successful unlock using synthetic data, showing that the original test document was recovered; do not show the passphrase.

### Responsive layout and error handling

- [ ] `19-responsive-desktop.png` — dashboard at desktop width.
- [ ] `20-responsive-tablet.png` — dashboard at tablet width.
- [ ] `21-responsive-phone.png` — dashboard at phone width.
- [ ] `22-supported-file-types.png` — upload panel showing the accepted PDF, TXT, and DOCX formats. Unsupported image formats are blocked before upload by the browser chooser/client-side validation; do not describe this as a server-side rejection test.
- [ ] `23-invalid-document-error.png` — clear, recoverable message after trying a deliberately malformed test document.

### Capture and naming steps

1. Open the target screen and crop out unrelated apps or private browser details.
2. Press **Windows key + Shift + S**, drag around the useful screen area, then open the Snipping Tool notification.
3. Save the image into `C:\Users\11\Documents\Codex\pii-redaction-system\docs\evidence\screenshots\` with the filename listed above.
4. Only mark a screenshot complete after the matching behavior has actually succeeded. If a check fails, save the error as a separate clearly named troubleshooting image and do not present it as a passing result.

The DOCX sample and encryption checks are newly added requirements. Capture their passing screenshots only after the DOCX scan, redaction, wrong-passphrase rejection, and correct unlock have each been repeated successfully.
