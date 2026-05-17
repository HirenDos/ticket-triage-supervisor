# Copyright (c) 2026 Hiren Doshi. All rights reserved.
# Licensed under the Proprietary Software License — see LICENSE file for terms.

"""
Attachment reader skill: reads and extracts content from support case attachments.

Handles images (base64 for Claude vision), log/text files, CSV exports
(converted to markdown table), PDF files (via pdfplumber), and JSON exports.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import logging
from pathlib import Path

from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Maximum characters to return for text-based attachments before truncation
MAX_TEXT_CHARS: int = 4_000

# Maximum file size in bytes before truncation is applied
MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB


class AttachmentContent(BaseModel):
    """
    Processed content extracted from a support case attachment.

    Exactly one of text_content or image_base64 will be populated
    depending on the attachment type.
    """

    filename: str
    content_type: str          # "image" | "log" | "csv" | "pdf" | "json" | "text" | "unsupported" | "error"
    text_content: str | None   # populated for text-based attachments
    image_base64: str | None   # populated for image attachments
    truncated: bool
    extraction_method: str


def read_attachment(filename: str, raw_content: bytes) -> AttachmentContent:
    """
    Read and extract content from a support case attachment file.

    Dispatches to the appropriate extractor based on file extension.
    Images are base64-encoded for Claude vision consumption. Text-based
    formats (log, csv, json, txt) are converted to readable text. PDFs
    are extracted using pdfplumber. Content exceeding MAX_TEXT_CHARS is
    truncated with a notice appended.

    Args:
        filename: Original filename including extension (e.g. "error.log").
        raw_content: Raw file bytes.

    Returns:
        AttachmentContent with populated fields appropriate for the type.

    Raises:
        None — all errors are caught and returned as content_type="error".
    """
    suffix = Path(filename).suffix.lower()

    try:
        if len(raw_content) > MAX_FILE_SIZE_BYTES:
            raw_content = raw_content[:MAX_FILE_SIZE_BYTES]
            _size_truncated = True
        else:
            _size_truncated = False

        if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}:
            return _read_image(filename, raw_content)

        if suffix in {".log", ".txt"}:
            return _read_text(filename, raw_content, content_type="log", method="plain-text")

        if suffix == ".csv":
            return _read_csv(filename, raw_content)

        if suffix == ".pdf":
            return _read_pdf(filename, raw_content)

        if suffix == ".json":
            return _read_json(filename, raw_content)

        logger.warning("Unsupported attachment format: %s", filename)
        return AttachmentContent(
            filename=filename,
            content_type="unsupported",
            text_content=f"Unsupported file format: {suffix}",
            image_base64=None,
            truncated=False,
            extraction_method="none",
        )

    except Exception as exc:  # noqa: BLE001
        logger.error("Failed to read attachment %s: %s", filename, exc)
        return AttachmentContent(
            filename=filename,
            content_type="error",
            text_content=f"Error extracting content: {exc}",
            image_base64=None,
            truncated=False,
            extraction_method="error",
        )


def _read_image(filename: str, raw_content: bytes) -> AttachmentContent:
    """
    Encode an image as base64 for Claude vision API consumption.

    Args:
        filename: Image filename.
        raw_content: Raw image bytes.

    Returns:
        AttachmentContent with image_base64 populated.

    Raises:
        None.
    """
    encoded = base64.b64encode(raw_content).decode("utf-8")
    return AttachmentContent(
        filename=filename,
        content_type="image",
        text_content=None,
        image_base64=encoded,
        truncated=False,
        extraction_method="base64-encode",
    )


def _read_text(filename: str, raw_content: bytes, content_type: str, method: str) -> AttachmentContent:
    """
    Decode a plain-text file and truncate if necessary.

    Args:
        filename: Text filename.
        raw_content: Raw file bytes.
        content_type: The content type label to assign (e.g. "log", "text").
        method: Extraction method label.

    Returns:
        AttachmentContent with text_content populated.

    Raises:
        None.
    """
    text = raw_content.decode("utf-8", errors="replace")
    truncated = len(text) > MAX_TEXT_CHARS
    if truncated:
        text = text[:MAX_TEXT_CHARS] + f"\n\n[... truncated — original length {len(text)} chars ...]"
    return AttachmentContent(
        filename=filename,
        content_type=content_type,
        text_content=text,
        image_base64=None,
        truncated=truncated,
        extraction_method=method,
    )


def _read_csv(filename: str, raw_content: bytes) -> AttachmentContent:
    """
    Parse a CSV file and convert it to a markdown table for LLM consumption.

    Handles encoding errors gracefully. Truncates the output if it exceeds
    MAX_TEXT_CHARS characters.

    Args:
        filename: CSV filename.
        raw_content: Raw CSV bytes.

    Returns:
        AttachmentContent with text_content as a markdown table.

    Raises:
        None.
    """
    text = raw_content.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)

    if not rows:
        return AttachmentContent(
            filename=filename,
            content_type="csv",
            text_content="(empty CSV file)",
            image_base64=None,
            truncated=False,
            extraction_method="csv-to-markdown",
        )

    headers = rows[0]
    separator = "|" + "|".join(["---"] * len(headers)) + "|"
    header_row = "|" + "|".join(headers) + "|"
    data_rows = ["|" + "|".join(r) + "|" for r in rows[1:]]

    markdown = "\n".join([header_row, separator] + data_rows)
    truncated = len(markdown) > MAX_TEXT_CHARS
    if truncated:
        markdown = markdown[:MAX_TEXT_CHARS] + f"\n\n[... truncated — {len(rows) - 1} total rows ...]"

    return AttachmentContent(
        filename=filename,
        content_type="csv",
        text_content=markdown,
        image_base64=None,
        truncated=truncated,
        extraction_method="csv-to-markdown",
    )


def _read_pdf(filename: str, raw_content: bytes) -> AttachmentContent:
    """
    Extract text from a PDF file using pdfplumber.

    Falls back to an error message if pdfplumber is not available or the
    PDF is corrupted.

    Args:
        filename: PDF filename.
        raw_content: Raw PDF bytes.

    Returns:
        AttachmentContent with text_content populated from PDF text.

    Raises:
        None.
    """
    try:
        import pdfplumber  # type: ignore[import]
    except ImportError:
        return AttachmentContent(
            filename=filename,
            content_type="error",
            text_content="pdfplumber is not installed — cannot extract PDF text.",
            image_base64=None,
            truncated=False,
            extraction_method="pdfplumber",
        )

    pages_text: list[str] = []
    with pdfplumber.open(io.BytesIO(raw_content)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            pages_text.append(page_text)

    full_text = "\n\n".join(pages_text)
    truncated = len(full_text) > MAX_TEXT_CHARS
    if truncated:
        full_text = full_text[:MAX_TEXT_CHARS] + "\n\n[... truncated ...]"

    return AttachmentContent(
        filename=filename,
        content_type="pdf",
        text_content=full_text,
        image_base64=None,
        truncated=truncated,
        extraction_method="pdfplumber",
    )


def _read_json(filename: str, raw_content: bytes) -> AttachmentContent:
    """
    Parse a JSON file and pretty-print it for LLM consumption.

    Falls back to raw text if the content is not valid JSON.

    Args:
        filename: JSON filename.
        raw_content: Raw JSON bytes.

    Returns:
        AttachmentContent with text_content as formatted JSON or raw text.

    Raises:
        None.
    """
    text = raw_content.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
        formatted = json.dumps(parsed, indent=2)
    except json.JSONDecodeError:
        formatted = text

    truncated = len(formatted) > MAX_TEXT_CHARS
    if truncated:
        formatted = formatted[:MAX_TEXT_CHARS] + "\n\n[... truncated ...]"

    return AttachmentContent(
        filename=filename,
        content_type="json",
        text_content=formatted,
        image_base64=None,
        truncated=truncated,
        extraction_method="json-pretty-print",
    )


def format_attachments_for_prompt(attachments: list[AttachmentContent]) -> str:
    """
    Format a list of processed attachments into a single string for LLM prompts.

    Images are represented as "[IMAGE: filename — base64 encoded, available for vision]".
    Text-based attachments are included inline with a header.

    Args:
        attachments: List of AttachmentContent objects (already processed).

    Returns:
        A formatted string suitable for inclusion in a Claude prompt.

    Raises:
        None.
    """
    if not attachments:
        return "(no attachments)"

    parts: list[str] = []
    for att in attachments:
        if att.content_type == "image":
            parts.append(f"[IMAGE ATTACHMENT: {att.filename} — base64 encoded, available for vision API]")
        elif att.text_content:
            header = f"--- ATTACHMENT: {att.filename} ({att.content_type}) ---"
            truncation_note = " [TRUNCATED]" if att.truncated else ""
            parts.append(f"{header}{truncation_note}\n{att.text_content}")
        else:
            parts.append(f"[ATTACHMENT: {att.filename} — no content extracted]")

    return "\n\n".join(parts)
