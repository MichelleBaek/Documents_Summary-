import re
from dataclasses import dataclass
from io import BytesIO

from docx import Document
from pypdf import PdfReader


class DocumentExtractionError(ValueError):
    """문서에서 분석 가능한 텍스트를 만들 수 없을 때 발생합니다."""


@dataclass(frozen=True)
class ExtractedDocumentUnit:
    unit_type: str
    unit_number: int
    text: str


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str
    file_type: str
    text: str
    analysis_units: tuple[ExtractedDocumentUnit, ...]

    @property
    def text_length(self) -> int:
        return len(self.text)


def extract_document_text(filename: str, content: bytes, file_type: str) -> ExtractedDocument:
    """검증된 파일에서 형식별 분석 단위를 추출하고 텍스트를 정리합니다.

    PDF는 실제 페이지 번호 단위, DOCX와 TXT는 문단 단위로 반환합니다.
    이미지 PDF OCR과 표 구조 복원은 MVP 범위에 포함하지 않습니다.
    """
    try:
        if file_type == ".pdf":
            raw_units = _extract_pdf_units(content)
        elif file_type == ".docx":
            raw_units = _extract_docx_units(content)
        elif file_type == ".txt":
            raw_units = _extract_txt_units(content)
        else:
            raise DocumentExtractionError("지원하지 않는 문서 형식입니다.")
    except DocumentExtractionError:
        raise
    except Exception as error:
        raise DocumentExtractionError(
            "파일을 읽을 수 없습니다. 손상되지 않은 파일인지 확인한 뒤 다시 업로드해주세요."
        ) from error

    analysis_units = tuple(
        ExtractedDocumentUnit(unit_type=unit_type, unit_number=unit_number, text=normalized_text)
        for unit_type, unit_number, raw_text in raw_units
        if (normalized_text := normalize_document_text(raw_text))
    )
    if not analysis_units:
        raise DocumentExtractionError(
            "문서에서 분석 가능한 텍스트를 찾을 수 없습니다. 텍스트가 포함된 파일을 업로드해주세요."
        )

    return ExtractedDocument(
        filename=filename,
        file_type=file_type,
        text="\n\n".join(unit.text for unit in analysis_units),
        analysis_units=analysis_units,
    )


def normalize_document_text(text: str) -> str:
    """원문 의미를 바꾸지 않고 반복 공백과 과도한 빈 줄만 정리합니다."""
    normalized_lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        normalized_lines.append(re.sub(r"[ \t]+", " ", line).strip())

    normalized_text = "\n".join(normalized_lines)
    return re.sub(r"\n{3,}", "\n\n", normalized_text).strip()


def _extract_pdf_units(content: bytes) -> list[tuple[str, int, str]]:
    reader = PdfReader(BytesIO(content))
    if reader.is_encrypted:
        raise DocumentExtractionError(
            "암호화된 PDF는 읽을 수 없습니다. 암호를 제거한 파일을 업로드해주세요."
        )

    return [("page", page_number, page.extract_text() or "") for page_number, page in enumerate(reader.pages, start=1)]


def _extract_docx_units(content: bytes) -> list[tuple[str, int, str]]:
    document = Document(BytesIO(content))
    raw_blocks = [paragraph.text for paragraph in document.paragraphs]

    for table in document.tables:
        for row in table.rows:
            cell_texts = []
            seen_cells = set()
            for cell in row.cells:
                cell_identity = id(cell._tc)
                if cell_identity not in seen_cells:
                    seen_cells.add(cell_identity)
                    cell_texts.append(cell.text)
            if cell_texts:
                raw_blocks.append(" | ".join(cell_texts))

    return [("paragraph", number, text) for number, text in enumerate(raw_blocks, start=1)]


def _extract_txt_units(content: bytes) -> list[tuple[str, int, str]]:
    raw_text = _decode_txt_text(content)
    paragraphs = re.split(r"\r?\n[ \t]*\r?\n+", raw_text)
    return [("paragraph", number, text) for number, text in enumerate(paragraphs, start=1)]


def _decode_txt_text(content: bytes) -> str:
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return content.decode("utf-16")
        except UnicodeDecodeError as error:
            raise DocumentExtractionError(
                "TXT 파일 인코딩을 읽을 수 없습니다. UTF-8, UTF-16 또는 CP949 형식으로 저장한 뒤 다시 업로드해주세요."
            ) from error

    for encoding in ("utf-8-sig", "utf-8", "cp949"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue

    raise DocumentExtractionError(
        "TXT 파일 인코딩을 읽을 수 없습니다. UTF-8, UTF-16 또는 CP949 형식으로 저장한 뒤 다시 업로드해주세요."
    )