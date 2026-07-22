import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BACKEND_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_ROOT / ".env")


def _allowed_extensions() -> tuple[str, ...]:
    configured_value = os.getenv("ALLOWED_DOCUMENT_EXTENSIONS", ".pdf,.txt,.docx")
    return tuple(
        extension.strip().lower()
        for extension in configured_value.split(",")
        if extension.strip()
    )


@dataclass(frozen=True)
class Settings:
    max_upload_size_mb: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))
    allowed_document_extensions: tuple[str, ...] = _allowed_extensions()
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5.4-nano")
    max_analysis_text_length: int = int(os.getenv("MAX_ANALYSIS_TEXT_LENGTH", "200000"))

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


settings = Settings()