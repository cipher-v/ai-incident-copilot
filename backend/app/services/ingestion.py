from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class KnowledgeDocumentDraft:
    title: str
    source_type: str
    service: str
    severity: str | None
    tags: list[str]
    content: str


class KnowledgeIngestionService:
    def __init__(
        self,
        *,
        chunk_threshold_chars: int = 3500,
        chunk_threshold_lines: int = 120,
        max_chunk_chars: int = 2200,
        max_chunk_lines: int = 80,
        chunk_overlap_lines: int = 12,
    ) -> None:
        self.chunk_threshold_chars = chunk_threshold_chars
        self.chunk_threshold_lines = chunk_threshold_lines
        self.max_chunk_chars = max_chunk_chars
        self.max_chunk_lines = max_chunk_lines
        self.chunk_overlap_lines = chunk_overlap_lines

    def prepare_documents(
        self,
        *,
        title: str,
        source_type: str,
        service: str,
        severity: str | None,
        tags: list[str],
        content: str,
    ) -> list[KnowledgeDocumentDraft]:
        normalized_content = self._normalize_content(content)
        non_empty_lines = [line for line in normalized_content.split("\n") if line.strip()]
        if not self._should_chunk(normalized_content, non_empty_lines):
            return [
                KnowledgeDocumentDraft(
                    title=title,
                    source_type=source_type,
                    service=service,
                    severity=severity,
                    tags=self._dedupe_tags(tags),
                    content=normalized_content,
                )
            ]

        chunks = self._chunk_by_lines(non_empty_lines)
        total = len(chunks)
        return [
            KnowledgeDocumentDraft(
                title=f"{title} [part {index}/{total}]",
                source_type=source_type,
                service=service,
                severity=severity,
                tags=self._dedupe_tags([*tags, "chunked", f"part-{index}-of-{total}"]),
                content=chunk,
            )
            for index, chunk in enumerate(chunks, start=1)
        ]

    def _should_chunk(self, content: str, non_empty_lines: list[str]) -> bool:
        return len(content) > self.chunk_threshold_chars or len(non_empty_lines) > self.chunk_threshold_lines

    def _chunk_by_lines(self, lines: list[str]) -> list[str]:
        chunks: list[str] = []
        start = 0
        while start < len(lines):
            current_lines: list[str] = []
            current_chars = 0
            end = start
            while end < len(lines):
                line = lines[end].rstrip()
                additional_chars = len(line) + 1
                if current_lines and (
                    len(current_lines) >= self.max_chunk_lines
                    or current_chars + additional_chars > self.max_chunk_chars
                ):
                    break
                current_lines.append(line)
                current_chars += additional_chars
                end += 1

            chunk = "\n".join(current_lines).strip()
            if chunk:
                chunks.append(chunk)

            if end >= len(lines):
                break

            start = max(end - self.chunk_overlap_lines, start + 1)

        return chunks or ["\n".join(lines).strip()]

    def _normalize_content(self, content: str) -> str:
        return content.replace("\r\n", "\n").replace("\r", "\n").strip()

    def _dedupe_tags(self, tags: list[str]) -> list[str]:
        deduped: list[str] = []
        for tag in tags:
            cleaned = tag.strip()
            if cleaned and cleaned not in deduped:
                deduped.append(cleaned)
        return deduped
