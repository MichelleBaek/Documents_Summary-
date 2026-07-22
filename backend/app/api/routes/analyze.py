import logging

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.api.schemas.analyze import (
    DocumentAnalysisRequest,
    DocumentAnalysisResponse,
    DocumentAnalysisUnit,
)
from app.services.ai_service import (
    DocumentAnalysisConfigurationError,
    DocumentAnalysisProviderError,
    DocumentAnalysisResponseError,
    DocumentStageResponseError,
    DocumentValidationInputError,
    analyze_document,
)
from app.services.document_analysis_service import (
    DocumentExtractionError,
    extract_document_text,
)
from app.utils.file_validator import DocumentValidationError, validate_document_metadata


router = APIRouter(prefix="/api/documents", tags=["documents"])
logger = logging.getLogger(__name__)


@router.post(
    "/analyze",
    response_model=DocumentAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="문서 업로드부터 AI 분석·요약·검증까지 순차 처리",
)
async def analyze_uploaded_document(
    file: UploadFile = File(..., description="PDF, TXT 또는 DOCX 파일"),
) -> DocumentAnalysisResponse:
    """파일을 저장하지 않고 검증·추출·분석·요약·검증을 순서대로 수행합니다."""
    try:
        content = await file.read()
        extension = validate_document_metadata(file.filename, len(content))
        extracted_document = extract_document_text(file.filename or "", content, extension)
        request = DocumentAnalysisRequest(
            filename=extracted_document.filename,
            file_type=extracted_document.file_type,
            analysis_units=[
                DocumentAnalysisUnit(
                    unit_type=unit.unit_type,
                    unit_number=unit.unit_number,
                    text=unit.text,
                )
                for unit in extracted_document.analysis_units
            ],
        )
        return analyze_document(request)
    except (DocumentValidationError, DocumentExtractionError) as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    except DocumentValidationInputError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    except DocumentAnalysisConfigurationError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except DocumentStageResponseError as error:
        logger.warning("AI document workflow response validation failed: stage=%s", error.stage)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    except (DocumentAnalysisProviderError, DocumentAnalysisResponseError) as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    finally:
        await file.close()
