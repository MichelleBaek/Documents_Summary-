import json
import re
from dataclasses import dataclass

from openai import OpenAI
from pydantic import ValidationError

from app.api.schemas.analyze import (
    AnalysisItem,
    DocumentAnalysisRequest,
    DocumentAnalysisResponse,
    DocumentSummary,
    DocumentValidationResult,
    Evidence,
    KeywordItem,
)
from app.core.config import settings


EVIDENCE_RETRY_INSTRUCTIONS = """
The previous result could not be verified against the source. Create the result again and choose
only a candidate_id supplied in the source. If no candidate supports the item, use evidence: null.
"""

EVIDENCE_CANDIDATE_INSTRUCTIONS = """
Evidence objects use candidate_id only. Choose one candidate_id from the source list exactly as
provided. Do not create a quote, unit number, page number, paragraph number, or a new candidate_id.
Use evidence: null when no source candidate supports the item.
"""


class DocumentAnalysisConfigurationError(ValueError):
    """분석에 필요한 서버 설정이 준비되지 않았을 때 발생합니다."""


class DocumentValidationInputError(ValueError):
    """검증에 필요한 선행 결과가 없을 때 발생합니다."""


class DocumentAnalysisProviderError(RuntimeError):
    """OpenAI API 호출이 완료되지 않았을 때 발생합니다."""


class DocumentAnalysisResponseError(ValueError):
    """AI 응답이 요구 구조 또는 원문 근거 기준을 충족하지 못할 때 발생합니다."""


ANALYSIS_INSTRUCTIONS = """당신은 문서 분석 도우미입니다.
제공된 분석 단위 안에서만 문서를 분석하세요. 요약 생성과 최종 검증 결과는 만들지 마세요.
분석할 항목은 문서 주제, 작성 목적, 배경, 주요 내용, 결론 또는 요구사항, 주요 키워드입니다.
각 분석 항목의 evidence에는 인용문이 실제로 있는 분석 단위의 unit_type과 unit_number를 반드시 넣으세요.
PDF의 근거는 page 번호, DOCX와 TXT의 근거는 paragraph 번호입니다. 인용문은 해당 단위 텍스트에서 그대로 가져오세요.
원문에 정보가 없으면 content는 '확인 불가', evidence는 null로 설정하세요.
키워드는 인물, 기관, 일정, 숫자 정보, 핵심 개념, 기타 중 하나로 분류하세요.
출력은 지정된 JSON 스키마만 따르세요."""

SUMMARY_INSTRUCTIONS = """당신은 원문 근거 기반 문서 요약 도우미입니다.
제공된 원문 분석 단위와 구조화된 문서 분석 결과만 사용하세요.
원문에 없는 사실, 해석, 수치, 조건을 새로 추가하거나 과장하거나 단정하지 마세요.
분석 결과가 원문과 다르게 보이면 원문을 우선하세요.
문서 개요, 문서 목적, 주요 내용 목록, 결론 또는 핵심 메시지를 한국어로 간결하게 작성하세요.
확인할 수 없는 내용은 '확인 불가'로 작성하고, 주요 내용이 없으면 빈 목록을 사용하세요.
요약 검증, 점수, 경고, 추가 확인 항목은 만들지 마세요.
출력은 지정된 JSON 스키마만 따르세요."""

VALIDATION_INSTRUCTIONS = """당신은 원문 근거 기반 문서 검증 도우미입니다.
제공된 원문 분석 단위, 문서 분석 결과, 문서 요약만 사용하세요. 새로운 사실을 만들거나 원문과 요약을 임의로 수정하지 마세요.
아래 여섯 항목에서 실제로 확인되는 문제만 찾으세요: important_content_omission, meaning_mismatch, numbers_and_dates, conditions_and_exceptions, stronger_claim, needs_additional_confirmation.
문제를 찾으면 reason에 원문과 요약 또는 분석 결과의 관계를 설명하고, source_evidence에 실제 원문 위치와 인용문을 넣고, human_review_item에 사람이 확인할 항목을 작성하세요.
원문 근거를 찾을 수 없는 문제는 만들지 마세요. 문제가 없으면 passed는 true, issues와 human_review_items는 빈 목록으로 설정하세요.
문제가 하나라도 있으면 passed는 false로 설정하세요. 출력은 지정된 JSON 스키마만 따르세요."""


class DocumentStageResponseError(DocumentAnalysisResponseError):
    def __init__(self, stage: str):
        self.stage = stage
        message = (
            "AI 분석 결과의 원문 근거를 확인할 수 없습니다. 잠시 후 다시 시도해주세요."
            if stage == "analysis"
            else "AI 검증 결과를 원문 근거와 일치시키지 못했습니다. 잠시 후 다시 시도해주세요."
        )
        super().__init__(message)


def analyze_document(request: DocumentAnalysisRequest, client: OpenAI | None = None) -> DocumentAnalysisResponse:
    """원문 추출, 분석, 요약, 검증을 순서대로 수행합니다."""
    if not request.text.strip():
        raise DocumentValidationInputError(
            "검증에 필요한 원문 텍스트가 준비되지 않았습니다. 문서 추출 기능을 먼저 완료해주세요."
        )
    _validate_analysis_configuration(request)
    api_client = client or OpenAI(api_key=settings.openai_api_key)
    try:
        analysis = _request_verified_document_analysis(request, api_client)
    except DocumentAnalysisResponseError as error:
        raise DocumentStageResponseError("analysis") from error
    summary = _request_document_summary(request, analysis, api_client)
    validation = validate_document_result(request, analysis, summary, api_client)
    return analysis.model_copy(
        update={
            "summary": summary,
            "validation": validation,
            "message": "AI 문서 분석, 요약 생성, 검증이 완료되었습니다.",
        }
    )


def validate_document_result(
    request: DocumentAnalysisRequest,
    analysis: DocumentAnalysisResponse | None,
    summary: DocumentSummary | None,
    client: OpenAI,
) -> DocumentValidationResult:
    """선행 결과가 준비된 경우에만 원문 기반 검증 결과를 생성합니다."""
    if not request.text.strip() or analysis is None or summary is None:
        raise DocumentValidationInputError(
            "검증에 필요한 원문 텍스트, AI 문서 분석 결과, AI 요약 결과가 준비되지 않았습니다. 선행 기능을 먼저 완료해주세요."
        )
    for attempt in range(2):
        try:
            return _request_document_validation(
                request,
                analysis,
                summary,
                client,
                retry_evidence=attempt == 1,
            )
        except DocumentAnalysisResponseError as error:
            if attempt == 1:
                raise DocumentStageResponseError("validation") from error

    raise AssertionError("Validation retry loop did not return a result.")


def _validate_analysis_configuration(request: DocumentAnalysisRequest) -> None:
    if request.text_length > settings.max_analysis_text_length:
        raise DocumentAnalysisConfigurationError(
            f"분석 가능한 텍스트는 최대 {settings.max_analysis_text_length:,}자입니다. 문서를 나누어 다시 분석해주세요."
        )
    if not settings.openai_api_key:
        raise DocumentAnalysisConfigurationError(
            "OpenAI API 키가 설정되지 않았습니다. backend/.env 파일에 OPENAI_API_KEY를 설정해주세요."
        )


@dataclass(frozen=True)
class EvidenceCandidate:
    candidate_id: str
    unit_type: str
    unit_number: int
    quote: str


def _build_evidence_candidates(request: DocumentAnalysisRequest) -> dict[str, EvidenceCandidate]:
    candidates: dict[str, EvidenceCandidate] = {}
    for unit in request.analysis_units:
        sentences = [part.strip() for part in re.split(r"(?<=[.!?\u3002\uff01\uff1f])\s+|\n+", unit.text) if part.strip()]
        for index, quote in enumerate(sentences or [unit.text.strip()], start=1):
            candidate_id = f"{unit.unit_type}-{unit.unit_number}-s{index}"
            candidates[candidate_id] = EvidenceCandidate(candidate_id, unit.unit_type, unit.unit_number, quote)
    return candidates


def _resolve_evidence_candidates(payload: dict, candidates: dict[str, EvidenceCandidate]) -> dict:
    def resolve(value):
        if isinstance(value, list):
            return [resolve(item) for item in value]
        if not isinstance(value, dict):
            return value
        if set(value) == {"candidate_id"}:
            candidate = candidates.get(value["candidate_id"])
            if candidate is None:
                raise DocumentAnalysisResponseError("AI evidence candidate is not in the source.")
            return {"unit_type": candidate.unit_type, "unit_number": candidate.unit_number, "quote": candidate.quote}
        return {key: resolve(item) for key, item in value.items()}

    return resolve(payload)


def _schema_with_evidence_candidates(schema: dict, candidates: dict[str, EvidenceCandidate]) -> dict:
    evidence_schema = schema["$defs"]["Evidence"]
    evidence_schema["properties"] = {"candidate_id": {"type": "string", "enum": list(candidates)}}
    evidence_schema["required"] = ["candidate_id"]
    return _prepare_structured_schema(schema)


def _format_source_units_with_candidates(request: DocumentAnalysisRequest, candidates: dict[str, EvidenceCandidate]) -> str:
    lines: list[str] = []
    for unit in request.analysis_units:
        lines.append(f"[{unit.unit_type} {unit.unit_number}]")
        unit_candidates = [candidate for candidate in candidates.values() if candidate.unit_type == unit.unit_type and candidate.unit_number == unit.unit_number]
        lines.extend(f"[{candidate.candidate_id}] {candidate.quote}" for candidate in unit_candidates)
    return "\n".join(lines)


def _request_verified_document_analysis(request: DocumentAnalysisRequest, client: OpenAI) -> DocumentAnalysisResponse:
    for attempt in range(2):
        analysis = _request_document_analysis(request, client, retry_evidence=attempt == 1)
        try:
            _validate_evidence(analysis, request)
            return analysis
        except DocumentAnalysisResponseError:
            if attempt == 1:
                raise

    raise AssertionError("Evidence validation retry loop did not return a result.")


def _request_document_analysis(
    request: DocumentAnalysisRequest,
    client: OpenAI,
    *,
    retry_evidence: bool = False,
) -> DocumentAnalysisResponse:
    candidates = _build_evidence_candidates(request)
    analysis_input = _build_analysis_input(request) + "\n\nEvidence candidates:\n" + _format_source_units_with_candidates(request, candidates)
    output_text = _create_structured_response(
        client=client, schema_name="document_analysis", schema=_analysis_schema(candidates),
        instructions=ANALYSIS_INSTRUCTIONS + EVIDENCE_CANDIDATE_INSTRUCTIONS + (EVIDENCE_RETRY_INSTRUCTIONS if retry_evidence else ""),
        user_input=_build_analysis_input(request), failure_message="AI 문서 분석을 완료하지 못했습니다. 잠시 후 다시 시도해주세요.",
    )
    try:
        return DocumentAnalysisResponse.model_validate({
            **_resolve_evidence_candidates(json.loads(output_text), candidates), "filename": request.filename, "file_type": request.file_type,
            "text_length": request.text_length, "summary": None, "validation": None, "message": "AI 문서 분석이 완료되었습니다.",
        })
    except (json.JSONDecodeError, ValidationError) as error:
        raise DocumentAnalysisResponseError("AI 분석 응답 형식이 올바르지 않습니다. 잠시 후 다시 시도해주세요.") from error


def _request_document_summary(request: DocumentAnalysisRequest, analysis: DocumentAnalysisResponse, client: OpenAI) -> DocumentSummary:
    output_text = _create_structured_response(
        client=client, schema_name="document_summary", schema=_prepare_structured_schema(DocumentSummary.model_json_schema()), instructions=SUMMARY_INSTRUCTIONS,
        user_input=_build_summary_input(request, analysis), failure_message="AI 요약 생성을 완료하지 못했습니다. 잠시 후 다시 시도해주세요.",
    )
    try:
        return DocumentSummary.model_validate(json.loads(output_text))
    except (json.JSONDecodeError, ValidationError) as error:
        raise DocumentAnalysisResponseError("AI 요약 응답 형식이 올바르지 않습니다. 잠시 후 다시 시도해주세요.") from error


def _request_document_validation(
    request: DocumentAnalysisRequest,
    analysis: DocumentAnalysisResponse,
    summary: DocumentSummary,
    client: OpenAI,
    *,
    retry_evidence: bool = False,
) -> DocumentValidationResult:
    candidates = _build_evidence_candidates(request)
    validation_input = _build_validation_input(request, analysis, summary) + "\n\nEvidence candidates:\n" + _format_source_units_with_candidates(request, candidates)
    output_text = _create_structured_response(
        client=client, schema_name="document_validation", schema=_schema_with_evidence_candidates(DocumentValidationResult.model_json_schema(), candidates),
        instructions=VALIDATION_INSTRUCTIONS + EVIDENCE_CANDIDATE_INSTRUCTIONS + (EVIDENCE_RETRY_INSTRUCTIONS if retry_evidence else ""),
        user_input=_build_validation_input(request, analysis, summary), failure_message="AI 검증 결과 생성을 완료하지 못했습니다. 잠시 후 다시 시도해주세요.",
    )
    try:
        validation = DocumentValidationResult.model_validate(_resolve_evidence_candidates(json.loads(output_text), candidates))
    except (json.JSONDecodeError, ValidationError) as error:
        raise DocumentAnalysisResponseError("AI 검증 응답 형식이 올바르지 않습니다. 잠시 후 다시 시도해주세요.") from error

    if validation.passed != (not validation.issues):
        raise DocumentAnalysisResponseError("AI 검증 결과의 통과 여부와 문제 목록이 일치하지 않습니다. 잠시 후 다시 시도해주세요.")
    for issue in validation.issues:
        _validate_evidence_location(issue.source_evidence, request)
    return validation


def _create_structured_response(*, client: OpenAI, schema_name: str, schema: dict, instructions: str, user_input: str, failure_message: str) -> str:
    try:
        response = client.responses.create(
            model=settings.openai_model,
            input=[{"role": "developer", "content": instructions}, {"role": "user", "content": user_input}],
            text={"format": {"type": "json_schema", "name": schema_name, "strict": True, "schema": schema}},
        )
    except Exception as error:
        raise DocumentAnalysisProviderError(failure_message) from error
    output_text = getattr(response, "output_text", "")
    if not output_text:
        raise DocumentAnalysisResponseError("AI 응답이 비어 있습니다. 잠시 후 다시 시도해주세요.")
    return output_text


def _build_analysis_input(request: DocumentAnalysisRequest) -> str:
    return f"파일명: {request.filename}\n파일 형식: {request.file_type}\n정리된 텍스트 길이: {request.text_length}\n\n분석 단위 원문:\n{_format_source_units(request)}"


def _build_summary_input(request: DocumentAnalysisRequest, analysis: DocumentAnalysisResponse) -> str:
    analysis_result = analysis.model_dump(exclude={"filename", "file_type", "text_length", "summary", "validation", "message"}, mode="json")
    return f"파일명: {request.filename}\n\n원문 분석 단위:\n{_format_source_units(request)}\n\n구조화된 문서 분석 결과:\n{json.dumps(analysis_result, ensure_ascii=False)}"


def _build_validation_input(request: DocumentAnalysisRequest, analysis: DocumentAnalysisResponse, summary: DocumentSummary) -> str:
    analysis_result = analysis.model_dump(exclude={"filename", "file_type", "text_length", "summary", "validation", "message"}, mode="json")
    return (
        f"원문 분석 단위:\n{_format_source_units(request)}\n\n"
        f"AI 문서 분석 결과:\n{json.dumps(analysis_result, ensure_ascii=False)}\n\n"
        f"AI 요약 결과:\n{json.dumps(summary.model_dump(mode='json'), ensure_ascii=False)}"
    )


def _build_validation_input(
    request: DocumentAnalysisRequest,
    analysis: DocumentAnalysisResponse,
    summary: DocumentSummary,
) -> str:
    candidates = _build_evidence_candidates(request)
    analysis_result = analysis.model_dump(exclude={"filename", "file_type", "text_length", "summary", "validation", "message"}, mode="json")
    return (
        f"Source units:\n{_format_source_units(request)}\n\n"
        f"Evidence candidates:\n{_format_source_units_with_candidates(request, candidates)}\n\n"
        f"Analysis result:\n{json.dumps(analysis_result, ensure_ascii=False)}\n\n"
        f"Summary result:\n{json.dumps(summary.model_dump(mode='json'), ensure_ascii=False)}"
    )


def _format_source_units(request: DocumentAnalysisRequest) -> str:
    return "\n\n".join(f"[{unit.unit_type} {unit.unit_number}]\n{unit.text}" for unit in request.analysis_units)


def _build_analysis_input(request: DocumentAnalysisRequest) -> str:
    candidates = _build_evidence_candidates(request)
    return (
        f"File name: {request.filename}\nFile type: {request.file_type}\n"
        f"Source units:\n{_format_source_units(request)}\n\n"
        f"Evidence candidates:\n{_format_source_units_with_candidates(request, candidates)}"
    )


def _analysis_schema(candidates: dict[str, EvidenceCandidate] | None = None) -> dict:
    schema = DocumentAnalysisResponse.model_json_schema()
    for field_name in ("filename", "file_type", "text_length", "summary", "validation", "message"):
        schema["properties"].pop(field_name, None)
        if field_name in schema["required"]:
            schema["required"].remove(field_name)
    for definition_name in ("DocumentSummary", "DocumentValidationResult", "ValidationIssue"):
        schema.get("$defs", {}).pop(definition_name, None)
    return _schema_with_evidence_candidates(schema, candidates) if candidates else _prepare_structured_schema(schema)


def _prepare_structured_schema(value):
    """OpenAI Structured Outputs가 허용하는 JSON Schema 형태로 참조를 정리합니다."""
    if isinstance(value, list):
        return [_prepare_structured_schema(item) for item in value]
    if not isinstance(value, dict):
        return value

    prepared = {key: _prepare_structured_schema(item) for key, item in value.items()}
    if "$ref" in prepared:
        return {"$ref": prepared["$ref"]}
    return prepared


def _validate_evidence(analysis: DocumentAnalysisResponse, request: DocumentAnalysisRequest) -> None:
    for item in [analysis.topic, analysis.purpose, analysis.background, *analysis.key_points, *analysis.conclusion_or_requirements]:
        _validate_item_evidence(item, request)
    for keyword in analysis.keywords:
        _validate_item_evidence(keyword, request)


def _validate_item_evidence(item: AnalysisItem | KeywordItem, request: DocumentAnalysisRequest) -> None:
    if item.evidence:
        _validate_evidence_location(item.evidence, request)


def _normalize_evidence_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _validate_evidence_location(evidence: Evidence, request: DocumentAnalysisRequest) -> None:
    for unit in request.analysis_units:
        if unit.unit_type == evidence.unit_type and unit.unit_number == evidence.unit_number:
            if evidence.quote in unit.text or _normalize_evidence_text(evidence.quote) in _normalize_evidence_text(unit.text):
                return
            break
    raise DocumentAnalysisResponseError("AI 결과의 원문 근거 위치 또는 인용문을 확인할 수 없습니다. 잠시 후 다시 시도해주세요.")
