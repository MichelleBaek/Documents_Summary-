from pathlib import Path

from app.core.config import settings


class DocumentValidationError(ValueError):
    """사용자가 수정할 수 있는 문서 입력 오류입니다."""


def validate_document_metadata(filename: str | None, size_bytes: int) -> str:
    if not filename:
        raise DocumentValidationError("파일명을 확인할 수 없습니다. 파일을 다시 선택해주세요.")

    extension = Path(filename).suffix.lower()
    if extension not in settings.allowed_document_extensions:
        allowed = ", ".join(settings.allowed_document_extensions)
        raise DocumentValidationError(
            f"지원하지 않는 파일 형식입니다. {allowed} 파일을 업로드해주세요."
        )

    if size_bytes == 0:
        raise DocumentValidationError("빈 파일은 분석할 수 없습니다. 내용이 있는 파일을 업로드해주세요.")

    if size_bytes > settings.max_upload_size_bytes:
        raise DocumentValidationError(
            f"파일 크기는 최대 {settings.max_upload_size_mb}MB까지 업로드할 수 있습니다. "
            "파일 용량을 줄이거나 문서를 나누어 다시 시도해주세요."
        )

    return extension