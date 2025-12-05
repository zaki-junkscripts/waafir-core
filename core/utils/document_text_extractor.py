import mimetypes
import re
import tempfile
import zipfile
from typing import Optional

import chardet
from PyPDF2 import PdfReader
from django.conf import settings

from core.utils.s3_utils import get_s3_client, parse_s3_url


class DocumentTextExtractionError(Exception):
    """Raised when document text cannot be extracted."""


MIME_ALIASES = {
    # Application specific shorthands we set elsewhere in the codebase
    "application/doc": "application/msword",
    "application/docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/ppt": "application/vnd.ms-powerpoint",
    "application/pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/xls": "application/vnd.ms-excel",
    "application/xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _normalize_content_type(content_type: Optional[str]) -> Optional[str]:
    """Map internal custom MIME shorthands to their canonical equivalents."""
    if not content_type:
        return None
    normalized = MIME_ALIASES.get(content_type.lower(), content_type)
    return normalized.lower()


def _detect_encoding(blob: bytes) -> str:
    """Best-effort detection of text encoding."""
    try:
        detection = chardet.detect(blob)
        encoding = detection.get("encoding")
        if encoding:
            return encoding
    except Exception:
        pass
    return "utf-8"


def _extract_plain_text(file_path: str) -> str:
    with open(file_path, "rb") as fp:
        data = fp.read()
    encoding = _detect_encoding(data)
    return data.decode(encoding, errors="ignore")


def _extract_pdf_text(file_path: str) -> str:
    reader = PdfReader(file_path)
    text_chunks = []
    for page in reader.pages:
        text_chunks.append(page.extract_text() or "")
    return "\n".join(text_chunks)


def _extract_docx_text(file_path: str) -> str:
    with zipfile.ZipFile(file_path) as zf:
        if "word/document.xml" not in zf.namelist():
            raise DocumentTextExtractionError("DOCX does not contain document.xml")
        xml_bytes = zf.read("word/document.xml")
    # Remove control characters that break XML parsers
    xml_clean = re.sub(rb"[\x00-\x08\x0B\x0C\x0E-\x1F]", b"", xml_bytes)
    try:
        import xml.etree.ElementTree as ET

        namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        root = ET.fromstring(xml_clean)
        texts = []
        for node in root.findall(".//w:t", namespaces=namespace):
            if node.text:
                texts.append(node.text)
        return "\n".join(texts)
    except Exception as exc:
        raise DocumentTextExtractionError(f"Failed to parse DOCX: {exc}") from exc


def _guess_content_type(document_version) -> Optional[str]:
    """Resolve MIME type from model metadata or file extension."""
    if getattr(document_version.document, "document_type", None):
        return document_version.document.document_type
    url = document_version.document_path or ""
    mime_type, _ = mimetypes.guess_type(url)
    return mime_type


def _extract_text_from_file(file_path: str, content_type: Optional[str]) -> str:
    if not content_type:
        return _extract_plain_text(file_path)

    content_type = _normalize_content_type(content_type) or content_type.lower()
    if "pdf" in content_type:
        return _extract_pdf_text(file_path)
    if content_type in ("text/plain", "text/csv", "text/markdown"):
        return _extract_plain_text(file_path)
    if content_type in (
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ):
        return _extract_docx_text(file_path)

    # Fallback: treat as plain text to attempt best-effort extraction
    return _extract_plain_text(file_path)


def extract_text_from_version(document_version) -> str:
    """
    Download the document version from S3 and extract its textual content.

    Args:
        document_version (DocumentVersion): Version to extract

    Returns:
        str: Extracted text
    """
    bucket, key = parse_s3_url(document_version.document_path)
    if not bucket or not key:
        raise DocumentTextExtractionError("Invalid document storage path")

    s3_client = get_s3_client()
    tmp_dir = getattr(settings, "FILE_UPLOAD_TEMP_DIR", None) or None
    with tempfile.NamedTemporaryFile(delete=True, dir=tmp_dir) as tmp_file:
        try:
            s3_client.download_fileobj(bucket, key, tmp_file)
        except Exception as exc:
            raise DocumentTextExtractionError(f"Failed to download document: {exc}") from exc

        tmp_file.flush()
        tmp_file.seek(0)

        content_type = _guess_content_type(document_version)
        text = _extract_text_from_file(tmp_file.name, content_type)

    sanitized = text.strip()
    if not sanitized:
        raise DocumentTextExtractionError("Document did not contain extractable text")
    return sanitized

