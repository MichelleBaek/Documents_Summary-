from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DocumentAnalysisUnit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_type: Literal["page", "paragraph"] = Field(description="분석 단위 유형")
    unit_number: int = Field(ge=1, description="PDF 페이지 번호 또는 문단 번호")
    text: str = Field(min_length=1, description="해당 분석 단위의 정리된 원문 텍스트")


class DocumentTextExtractionResponse(BaseModel):
    filename: str = Field(description="추출 대상 파일명")
    file_type: Literal[".pdf", ".txt", ".docx"] = Field(description="파일 확장자")
    text_length: int = Field(description="정리된 전체 텍스트 길이")
    text: str = Field(description="정리된 전체 원문 텍스트")
    analysis_units: list[DocumentAnalysisUnit] = Field(min_length=1, description="파일 형식에 따른 분석 단위")
    message: str = Field(description="처리 결과 안내")


class DocumentAnalysisRequest(BaseModel):
    # /extract 응답 전체를 붙여 넣어도 text와 text_length는 무시하고 단위에서 계산한다.
    model_config = ConfigDict(extra="ignore")

    filename: str = Field(min_length=1, description="텍스트 추출 API가 반환한 파일명")
    file_type: Literal[".pdf", ".txt", ".docx"] = Field(description="텍스트 추출 API가 반환한 파일 형식")
    analysis_units: list[DocumentAnalysisUnit] = Field(min_length=1, description="텍스트 추출 API가 반환한 분석 단위")

    @model_validator(mode="after")
    def validate_unit_type(self) -> "DocumentAnalysisRequest":
        expected_unit_type = "page" if self.file_type == ".pdf" else "paragraph"
        if any(unit.unit_type != expected_unit_type for unit in self.analysis_units):
            raise ValueError(f"{self.file_type} 문서의 분석 단위는 {expected_unit_type}여야 합니다.")
        return self

    @property
    def text(self) -> str:
        return "\n\n".join(unit.text for unit in self.analysis_units)

    @property
    def text_length(self) -> int:
        return len(self.text)


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_type: Literal["page", "paragraph"] = Field(description="근거가 있는 분석 단위 유형")
    unit_number: int = Field(ge=1, description="근거가 있는 페이지 또는 문단 번호")
    quote: str = Field(min_length=1, description="해당 단위 원문에서 그대로 인용한 문장 또는 구절")


class AnalysisItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, description="원문 근거 기반 분석 내용 또는 확인 불가")
    evidence: Evidence | None = Field(description="분석 내용과 연결된 원문 근거")


class KeywordItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal["인물", "기관", "일정", "숫자 정보", "핵심 개념", "기타"]
    value: str = Field(min_length=1)
    evidence: Evidence | None


class DocumentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_overview: str = Field(min_length=1, description="원문과 분석 결과에 근거한 문서 개요")
    document_purpose: str = Field(min_length=1, description="원문과 분석 결과에 근거한 문서 목적")
    key_points: list[str] = Field(description="원문과 분석 결과에 근거한 주요 내용 목록")
    conclusion_or_key_message: str = Field(min_length=1, description="원문과 분석 결과에 근거한 결론 또는 핵심 메시지")

class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issue_type: Literal[
        "important_content_omission",
        "meaning_mismatch",
        "numbers_and_dates",
        "conditions_and_exceptions",
        "stronger_claim",
        "needs_additional_confirmation",
    ] = Field(description="검증 문제 유형")
    reason: str = Field(min_length=1, description="문제가 되는 이유")
    source_evidence: Evidence = Field(description="문제 판단과 연결된 원문 근거")
    human_review_item: str = Field(min_length=1, description="사람이 원문에서 확인할 항목")


class DocumentValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool = Field(description="확인된 문제의 존재 여부를 반영한 검증 통과 여부")
    issues: list[ValidationIssue] = Field(description="확인이 필요한 문제 목록")
    human_review_items: list[str] = Field(description="사람이 추가로 확인할 항목 목록")
    message: str = Field(min_length=1, description="검증 결과 안내")

class DocumentAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str
    file_type: Literal[".pdf", ".txt", ".docx"]
    text_length: int = Field(ge=1)
    topic: AnalysisItem
    purpose: AnalysisItem
    background: AnalysisItem
    key_points: list[AnalysisItem]
    conclusion_or_requirements: list[AnalysisItem]
    keywords: list[KeywordItem]
    summary: DocumentSummary | None = Field(default=None, description="문서 분석 결과를 기반으로 생성한 요약")
    validation: DocumentValidationResult | None = Field(default=None, description="원문, 분석, 요약을 기반으로 생성한 검증 결과")
    message: str