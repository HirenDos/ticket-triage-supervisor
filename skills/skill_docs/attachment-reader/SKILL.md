# SKILL: Case Attachment Reader

## What I can do
Read and extract content from support case attachments:
- Screenshots (.png, .jpg): convert to base64 for Claude vision
- Log files (.log, .txt): extract as plain text, truncate to 4000 chars
- CSV exports (.csv): parse to markdown table format for LLM consumption
- PDF attachments (.pdf): extract text with pdfplumber
- JSON exports (.json): pretty-print for LLM consumption

## How to use me
```python
from skills.attachment_reader import read_attachment
result: AttachmentContent = read_attachment(
    filename: str,
    raw_content: bytes
) -> AttachmentContent
```

AttachmentContent:
  - filename: str
  - content_type: str              ("image" | "log" | "csv" | "pdf" | "json" | "text" | "unsupported" | "error")
  - text_content: str | None       (for text-based attachments)
  - image_base64: str | None       (for image attachments)
  - truncated: bool                (True if content was truncated)
  - extraction_method: str         (how the content was extracted)

## Formatting for prompts
```python
from skills.attachment_reader import format_attachments_for_prompt
prompt_text: str = format_attachments_for_prompt(attachments: list[AttachmentContent])
```

Returns a single string with all attachment contents formatted for LLM injection.
Images appear as `[IMAGE ATTACHMENT: filename — base64 encoded, available for vision API]`.
Text attachments are included inline with headers.

## Domain relevance filtering
The supervisor uses attachment metadata (filename, content_type) to send only
domain-relevant attachments to each worker agent. This reduces token usage per
agent call. Domain relevance hints are defined in `config/settings.py` under
`ATTACHMENT_DOMAIN_HINTS`.

## Failure modes
- Unsupported format: returns content_type="unsupported", logs warning
- Corrupted file or parse error: returns content_type="error", logs error
- File too large (>10MB): reads only first 10MB, may truncate further to 4000 chars
- pdfplumber not installed: returns error with installation instruction

## Truncation behavior
All text-based formats truncate output at MAX_TEXT_CHARS (4000 chars) and append
`[... truncated — original length N chars ...]` to indicate truncation occurred.
The `truncated` field on AttachmentContent will be True.
