from __future__ import annotations

import io
import re
from functools import lru_cache
from zipfile import BadZipFile, ZipFile

import pymupdf as fitz
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import NlpEngineProvider


CATEGORIES = ["Name", "Email address", "Phone number", "CNIC", "Date of birth"]
ENTITY_TO_CATEGORY = {
    "PERSON": "Name",
    "EMAIL_ADDRESS": "Email address",
    "CUSTOM_EMAIL": "Email address",
    "PHONE_NUMBER": "Phone number",
    "PK_PHONE": "Phone number",
    "PAKISTAN_CNIC": "CNIC",
    "DATE_OF_BIRTH": "Date of birth",
}
ANALYZER_ENTITIES = list(ENTITY_TO_CATEGORY)


class RedactionError(Exception):
    """Raised when protected output cannot be verified safely."""


@lru_cache(maxsize=1)
def _get_analyzer() -> AnalyzerEngine:
    config = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": "en_core_web_lg"}],
    }
    provider = NlpEngineProvider(nlp_configuration=config)
    analyzer = AnalyzerEngine(
        nlp_engine=provider.create_engine(),
        supported_languages=["en"],
    )
    recognizers = [
        PatternRecognizer(
            supported_entity="PAKISTAN_CNIC",
            patterns=[Pattern(
                name="pakistan_cnic",
                regex=r"(?<!\d)\d{5}[- ]?\d{7}[- ]?\d(?!\d)",
                score=0.92,
            )],
            context=["CNIC", "identity card", "national identity"],
        ),
        PatternRecognizer(
            supported_entity="CUSTOM_EMAIL",
            patterns=[Pattern(
                name="email_regex",
                regex=r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w.-])",
                score=0.86,
            )],
        ),
        PatternRecognizer(
            supported_entity="PK_PHONE",
            patterns=[Pattern(
                name="pakistan_mobile",
                regex=r"(?<!\w)(?:\+?92[- ]?|0)3\d{2}[- ]?\d{7}(?!\w)",
                score=0.88,
            )],
            context=["phone", "mobile", "contact", "telephone"],
        ),
        PatternRecognizer(
            supported_entity="DATE_OF_BIRTH",
            patterns=[Pattern(
                name="date_of_birth",
                regex=(
                    r"\b(?:0?[1-9]|[12]\d|3[01])[-/.](?:0?[1-9]|1[0-2])"
                    r"[-/.](?:19|20)\d{2}\b|"
                    r"\b(?:19|20)\d{2}[-/.](?:0?[1-9]|1[0-2])"
                    r"[-/.](?:0?[1-9]|[12]\d|3[01])\b"
                ),
                score=0.8,
            )],
            context=["date of birth", "dob", "birth date", "born"],
        ),
    ]
    for recognizer in recognizers:
        analyzer.registry.add_recognizer(recognizer)
    return analyzer


def extract_pdf_pages(data: bytes) -> list[str]:
    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise RedactionError(
            "This PDF could not be opened. Check that it is valid and not encrypted."
        ) from exc
    try:
        pages = []
        for page in document:
            page_text = page.get_text("text")
            if not page_text.strip() and page.get_images(full=True):
                raise RedactionError(
                    "This PDF contains a scanned or image-only page. OCR is outside "
                    "the current project scope, so no output was made."
                )
            pages.append(page_text)
    finally:
        document.close()
    if not pages or not any(page.strip() for page in pages):
        raise RedactionError(
            "This PDF has no selectable text. Scanned image-only PDFs are outside "
            "the current project scope because OCR is not included."
        )
    return pages


def _docx_paragraphs(document):
    """Yield body, table, header and footer paragraphs once each."""
    seen = set()

    def from_container(container):
        for paragraph in container.paragraphs:
            # Keep the XML element proxy itself in the set. Using id(marker) can be
            # reused by Python after temporary paragraph wrappers are collected.
            marker = paragraph._p
            if marker not in seen:
                seen.add(marker)
                yield paragraph
        for table in container.tables:
            for row in table.rows:
                for cell in row.cells:
                    yield from from_container(cell)

    yield from from_container(document)
    for section in document.sections:
        stories = [
            section.header, section.footer,
            section.first_page_header, section.first_page_footer,
            section.even_page_header, section.even_page_footer,
        ]
        for story in stories:
            yield from from_container(story)


def extract_docx_paragraphs(data: bytes) -> list[str]:
    try:
        with ZipFile(io.BytesIO(data)) as package:
            entries = package.infolist()
            expanded_size = sum(entry.file_size for entry in entries)
            if (
                len(entries) > 2_000
                or expanded_size > 50 * 1024 * 1024
                or any(
                    entry.file_size > 1024 * 1024
                    and entry.file_size / max(entry.compress_size, 1) > 200
                    for entry in entries
                )
            ):
                raise RedactionError(
                    "This Word file expands beyond the safe processing limit. No output was made."
                )
            if "[Content_Types].xml" not in package.namelist() or "word/document.xml" not in package.namelist():
                raise RedactionError("This is not a valid DOCX document.")
        document = Document(io.BytesIO(data))
        return [paragraph.text for paragraph in _docx_paragraphs(document)]
    except RedactionError:
        raise
    except BadZipFile as exc:
        raise RedactionError("This Word document is damaged or is not a valid DOCX file.") from exc
    except Exception as exc:
        raise RedactionError(
            "This Word document could not be opened. Check that it is a valid, unprotected DOCX file."
        ) from exc


def redact_docx(
    original: bytes,
    extracted_paragraphs: list[str],
    findings_by_paragraph: list[list[dict]],
) -> bytes:
    try:
        document = Document(io.BytesIO(original))
        paragraphs = list(_docx_paragraphs(document))
        if len(paragraphs) != len(extracted_paragraphs):
            raise RedactionError("The Word document changed during processing. Output was withheld.")
        for paragraph, expected_text, findings in zip(
            paragraphs, extracted_paragraphs, findings_by_paragraph
        ):
            if paragraph.text != expected_text:
                raise RedactionError("The Word document text could not be mapped safely. Output was withheld.")
            if findings:
                runs = paragraph.runs
                if "".join(run.text for run in runs) != expected_text:
                    raise RedactionError(
                        "Detected text in a complex Word paragraph could not be mapped safely. Output was withheld."
                    )
                _redact_docx_runs(runs, findings)
        output = io.BytesIO()
        document.save(output)
        protected = output.getvalue()
        check = extract_docx_paragraphs(protected)
        if len(check) != len(findings_by_paragraph):
            raise RedactionError("The generated Word file could not be verified. Output was withheld.")
        for text, findings in zip(check, findings_by_paragraph):
            normalized_output = _normalized(text)
            for finding in findings:
                if _contains_detected_value(finding["text"], normalized_output):
                    raise RedactionError(
                        "Word verification found detected text that remained extractable. Output was withheld."
                    )
        return protected
    except RedactionError:
        raise
    except Exception as exc:
        raise RedactionError("Word redaction failed. No output was made available.") from exc


def _redact_docx_runs(runs, findings: list[dict]) -> None:
    """Replace ranges across Word runs while leaving drawings and paragraph layout intact."""
    run_ranges = []
    offset = 0
    for run in runs:
        run_ranges.append((offset, offset + len(run.text)))
        offset += len(run.text)
    if offset == 0:
        raise RedactionError("Detected Word text could not be mapped safely. Output was withheld.")

    for start, end in reversed(_merged_ranges(findings)):
        affected = [
            i for i, (run_start, run_end) in enumerate(run_ranges)
            if run_start < end and run_end > start
        ]
        if not affected:
            raise RedactionError("Detected Word text could not be mapped safely. Output was withheld.")
        first, last = affected[0], affected[-1]
        first_start = start - run_ranges[first][0]
        last_end = end - run_ranges[last][0]
        first_text = runs[first].text
        last_text = runs[last].text
        if any("\t" in runs[i].text or "\n" in runs[i].text for i in affected):
            raise RedactionError(
                "Detected text overlaps a tab or line break in Word. Output was withheld for safety."
            )
        if first == last:
            replacement = first_text[:first_start] + "[REDACTED]" + first_text[last_end:]
            _replace_run_text_preserving_objects(runs[first], replacement)
        else:
            _replace_run_text_preserving_objects(
                runs[first], first_text[:first_start] + "[REDACTED]"
            )
            for index in affected[1:-1]:
                _replace_run_text_preserving_objects(runs[index], "")
            _replace_run_text_preserving_objects(runs[last], last_text[last_end:])


def _replace_run_text_preserving_objects(run, value: str) -> None:
    run_element = run._r
    text_nodes = run_element.findall(qn("w:t"))
    if text_nodes:
        insertion_index = list(run_element).index(text_nodes[0])
        for node in text_nodes:
            run_element.remove(node)
    else:
        insertion_index = len(run_element)
    if value:
        text_node = OxmlElement("w:t")
        text_node.text = value
        if value[:1].isspace() or value[-1:].isspace():
            text_node.set(qn("xml:space"), "preserve")
        run_element.insert(insertion_index, text_node)


def detect_pages(
    pages: list[str],
    selected_categories: list[str] | None = None,
) -> list[list[dict]]:
    analyzer = _get_analyzer()
    selected = set(CATEGORIES if selected_categories is None else selected_categories)
    active_entities = [
        entity for entity, category in ENTITY_TO_CATEGORY.items()
        if category in selected
    ]
    all_findings = []
    for text in pages:
        results = analyzer.analyze(
            text=text,
            language="en",
            entities=active_entities,
            score_threshold=0.35,
        )
        findings, seen = [], set()
        for result in results:
            category = ENTITY_TO_CATEGORY.get(result.entity_type)
            start, end = int(result.start), int(result.end)
            if category is None or category not in selected or start < 0 or end <= start or end > len(text):
                continue
            key = (start, end, category)
            if key in seen:
                continue
            seen.add(key)
            findings.append({
                "start": start,
                "end": end,
                "category": category,
                "text": text[start:end],
                "score": float(result.score),
            })
        all_findings.append(sorted(findings, key=lambda item: (item["start"], item["end"])))
    return all_findings


def _merged_ranges(findings: list[dict]) -> list[tuple[int, int]]:
    ranges = sorted((item["start"], item["end"]) for item in findings)
    merged = []
    for start, end in ranges:
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return [(start, end) for start, end in merged]


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).casefold()


def _contains_detected_value(value: str, normalized_output: str) -> bool:
    normalized_value = _normalized(value).strip()
    if not normalized_value:
        return False
    phrase = re.escape(normalized_value).replace(r"\ ", r"\s+")
    return re.search(r"(?<!\w)" + phrase + r"(?!\w)", normalized_output) is not None


def redact_text(text: str, findings: list[dict]) -> str:
    output = text
    for start, end in reversed(_merged_ranges(findings)):
        output = output[:start] + "[REDACTED]" + output[end:]
    normalized_output = _normalized(output)
    for finding in findings:
        value = _normalized(finding["text"]).strip()
        if _contains_detected_value(value, normalized_output):
            raise RedactionError(
                "Text redaction could not be verified. The output was withheld."
            )
    return output


def redact_pdf(original: bytes, extracted_pages: list[str],
               findings_by_page: list[list[dict]]) -> bytes:
    try:
        document = fitz.open(stream=original, filetype="pdf")
    except Exception as exc:
        raise RedactionError("This PDF could not be reopened for redaction.") from exc

    try:
        for page_number, findings in enumerate(findings_by_page):
            page = document[page_number]
            for finding in findings:
                rectangles = page.search_for(finding["text"])
                if not rectangles:
                    raise RedactionError(
                        "A detected item could not be mapped to its PDF text location. "
                        "The output was withheld for safety."
                    )
                for rectangle in rectangles:
                    page.add_redact_annot(rectangle, fill=(0, 0, 0), cross_out=False)
            if findings:
                page.apply_redactions()

        document.set_metadata({
            "author": "", "title": "", "subject": "", "keywords": "",
            "creator": "", "producer": "PII Redaction System",
            "creationDate": "", "modDate": "", "trapped": "",
        })
        try:
            document.del_xml_metadata()
        except Exception:
            pass
        stream = io.BytesIO()
        document.save(stream, garbage=4, deflate=True, clean=True)
        protected = stream.getvalue()
    except RedactionError:
        raise
    except Exception as exc:
        raise RedactionError("PDF redaction failed. No output was made available.") from exc
    finally:
        document.close()

    try:
        check = fitz.open(stream=protected, filetype="pdf")
        output_text = "\n".join(page.get_text("text") for page in check)
        check.close()
    except Exception as exc:
        raise RedactionError(
            "The generated PDF could not be reopened for verification. The output was withheld."
        ) from exc

    normalized_output = _normalized(output_text)
    for findings in findings_by_page:
        for finding in findings:
            value = _normalized(finding["text"]).strip()
            if _contains_detected_value(value, normalized_output):
                raise RedactionError(
                    "PDF verification found detected text that remained extractable. "
                    "The output was withheld."
                )
    return protected



