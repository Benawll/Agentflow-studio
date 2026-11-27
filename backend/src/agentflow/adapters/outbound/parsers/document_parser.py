"""PDF and Markdown document parser adapter."""

from io import BytesIO

from pypdf import PdfReader

from agentflow.domain.exceptions import InvalidDocumentError
from agentflow.domain.value_objects import SourceType


class PdfAndMarkdownParser:
    """Extracts plain text from PDF bytes or Markdown text."""

    async def extract_text(self, raw_content: bytes | str, source_type: SourceType) -> str:
        """Normalize raw PDF or Markdown content into plain text."""
        if source_type == SourceType.MARKDOWN:
            text = (
                raw_content.decode("utf-8", errors="replace")
                if isinstance(raw_content, bytes)
                else raw_content
            )
            if not text.strip():
                raise InvalidDocumentError("Markdown content is empty.")
            return text.strip()

        if source_type == SourceType.PDF:
            pdf_bytes = raw_content.encode("utf-8") if isinstance(raw_content, str) else raw_content
            if not pdf_bytes:
                raise InvalidDocumentError("PDF content is empty.")
            reader = PdfReader(BytesIO(pdf_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
            extracted = "\n\n".join(p.strip() for p in pages if p.strip())
            if not extracted:
                raise InvalidDocumentError("No extractable text found in PDF.")
            return extracted

        raise InvalidDocumentError(f"Unsupported source type: {source_type}")
