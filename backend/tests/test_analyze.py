import json
from io import BytesIO
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import UploadFile
from pydantic import ValidationError

from app.api.routes.analyze import analyze_uploaded_document
from app.api.schemas.analyze import DocumentAnalysisRequest, DocumentAnalysisUnit
from app.core.config import settings
from app.services.ai_service import (
    DocumentAnalysisConfigurationError,
    DocumentAnalysisResponseError,
    DocumentValidationInputError,
    _build_analysis_input,
    _build_summary_input,
    analyze_document,
    validate_document_result,
)
from app.services.document_analysis_service import (
    DocumentExtractionError,
    extract_document_text,
    normalize_document_text,
)
from app.utils.file_validator import DocumentValidationError, validate_document_metadata


class DocumentValidationTest(unittest.TestCase):
    def test_pdf_file_is_accepted(self) -> None:
        self.assertEqual(validate_document_metadata("report.pdf", 1024), ".pdf")

    def test_docx_file_is_accepted(self) -> None:
        self.assertEqual(validate_document_metadata("report.docx", 1024), ".docx")

    def test_unsupported_file_is_rejected(self) -> None:
        with self.assertRaises(DocumentValidationError):
            validate_document_metadata("report.exe", 1024)

    def test_empty_file_is_rejected(self) -> None:
        with self.assertRaises(DocumentValidationError):
            validate_document_metadata("empty.txt", 0)

    def test_file_larger_than_limit_is_rejected(self) -> None:
        with self.assertRaises(DocumentValidationError):
            validate_document_metadata("large.pdf", settings.max_upload_size_bytes + 1)


class DocumentTextExtractionTest(unittest.TestCase):
    def test_txt_is_split_into_paragraph_units(self) -> None:
        result = extract_document_text("notes.txt", b"First  paragraph.\n\nSecond\tparagraph.", ".txt")
        self.assertEqual(result.text, "First paragraph.\n\nSecond paragraph.")
        self.assertEqual([(unit.unit_type, unit.unit_number) for unit in result.analysis_units], [("paragraph", 1), ("paragraph", 2)])

    def test_utf16_txt_text_is_extracted(self) -> None:
        result = extract_document_text("notes.txt", "UTF-16 text".encode("utf-16"), ".txt")
        self.assertEqual(result.analysis_units[0].text, "UTF-16 text")

    def test_text_without_content_is_rejected(self) -> None:
        with self.assertRaises(DocumentExtractionError):
            extract_document_text("empty.txt", b" \n\t ", ".txt")

    def test_pdf_is_split_by_actual_page_number(self) -> None:
        fake_reader = SimpleNamespace(is_encrypted=False, pages=[SimpleNamespace(extract_text=lambda: ""), SimpleNamespace(extract_text=lambda: "Second page")])
        with patch("app.services.document_analysis_service.PdfReader", return_value=fake_reader):
            result = extract_document_text("report.pdf", b"pdf", ".pdf")
        self.assertEqual([(unit.unit_type, unit.unit_number) for unit in result.analysis_units], [("page", 2)])

    def test_docx_is_split_into_paragraph_units(self) -> None:
        fake_table = SimpleNamespace(rows=[SimpleNamespace(cells=[SimpleNamespace(text="Cell one", _tc=object()), SimpleNamespace(text="Cell two", _tc=object())])])
        fake_document = SimpleNamespace(paragraphs=[SimpleNamespace(text="First paragraph"), SimpleNamespace(text="Second paragraph")], tables=[fake_table])
        with patch("app.services.document_analysis_service.Document", return_value=fake_document):
            result = extract_document_text("report.docx", b"docx", ".docx")
        self.assertEqual([(unit.unit_type, unit.unit_number, unit.text) for unit in result.analysis_units], [("paragraph", 1, "First paragraph"), ("paragraph", 2, "Second paragraph"), ("paragraph", 3, "Cell one | Cell two")])

    def test_normalize_document_text_limits_blank_lines(self) -> None:
        self.assertEqual(normalize_document_text("A\n\n\n\nB"), "A\n\nB")


class IntegratedDocumentApiTest(unittest.IsolatedAsyncioTestCase):
    async def test_uploaded_file_is_extracted_then_passed_to_analysis(self) -> None:
        uploaded_file = UploadFile(filename="notes.txt", file=BytesIO(b"Integrated document text."))
        expected_result = object()

        with patch("app.api.routes.analyze.analyze_document", return_value=expected_result) as analyze_mock:
            result = await analyze_uploaded_document(uploaded_file)

        self.assertIs(result, expected_result)
        analysis_request = analyze_mock.call_args.args[0]
        self.assertEqual(analysis_request.filename, "notes.txt")
        self.assertEqual(analysis_request.file_type, ".txt")
        self.assertEqual(analysis_request.analysis_units[0].text, "Integrated document text.")

    def test_openapi_exposes_only_integrated_document_endpoint(self) -> None:
        from app.main import app

        paths = app.openapi()["paths"]
        self.assertIn("/api/documents/analyze", paths)
        self.assertNotIn("/api/documents/extract", paths)
        content_types = paths["/api/documents/analyze"]["post"]["requestBody"]["content"]
        self.assertIn("multipart/form-data", content_types)

class AiDocumentAnalysisTest(unittest.TestCase):
    def setUp(self) -> None:
        self.request = DocumentAnalysisRequest(filename="sample.txt", file_type=".txt", analysis_units=[DocumentAnalysisUnit(unit_type="paragraph", unit_number=1, text="The topic is AI document analysis."), DocumentAnalysisUnit(unit_type="paragraph", unit_number=2, text="The purpose is testing.")])
        self.settings = SimpleNamespace(openai_api_key="test-key", openai_model="gpt-5.4-nano", max_analysis_text_length=200000)

    def test_analysis_and_summary_are_returned(self) -> None:
        client = self._client_with_outputs(self._analysis_payload(), self._summary_payload(), self._validation_payload())
        with patch("app.services.ai_service.settings", self.settings):
            result = analyze_document(self.request, client=client)
        self.assertEqual(result.topic.content, "AI document analysis")
        self.assertIsNotNone(result.summary)
        self.assertEqual(result.summary.document_overview, "An AI document analysis test document.")
        self.assertEqual(result.summary.key_points, ["The topic is AI document analysis."])
        self.assertFalse(result.validation.passed)
        self.assertEqual(result.validation.issues[0].issue_type, "needs_additional_confirmation")
        self.assertEqual(client.responses.create.call_count, 3)

    def test_analysis_prompt_preserves_unit_labels(self) -> None:
        self.assertIn("[paragraph 1]", _build_analysis_input(self.request))
        self.assertIn("[paragraph 2]", _build_analysis_input(self.request))

    def test_summary_prompt_uses_source_and_analysis(self) -> None:
        client = self._client_with_outputs(self._analysis_payload(), self._summary_payload(), self._validation_payload())
        with patch("app.services.ai_service.settings", self.settings):
            analysis = analyze_document(self.request, client=client)
        prompt = _build_summary_input(self.request, analysis)
        self.assertIn("The topic is AI document analysis.", prompt)
        self.assertIn("AI document analysis", prompt)

    def test_validation_prompt_uses_source_analysis_and_summary(self) -> None:
        client = self._client_with_outputs(self._analysis_payload(), self._summary_payload(), self._validation_payload())
        with patch("app.services.ai_service.settings", self.settings):
            result = analyze_document(self.request, client=client)
        validation_call = client.responses.create.call_args_list[2]
        validation_prompt = validation_call.kwargs["input"][1]["content"]
        self.assertIn("The topic is AI document analysis.", validation_prompt)
        self.assertIn(result.summary.document_overview, validation_prompt)
        self.assertIn("AI document analysis", validation_prompt)

    def test_validation_requires_prior_results(self) -> None:
        client = self._client_with_outputs()
        with self.assertRaises(DocumentValidationInputError):
            validate_document_result(self.request, None, None, client)
    def test_missing_api_key_is_rejected(self) -> None:
        missing_key_settings = SimpleNamespace(openai_api_key=None, openai_model="gpt-5.4-nano", max_analysis_text_length=200000)
        with patch("app.services.ai_service.settings", missing_key_settings):
            with self.assertRaises(DocumentAnalysisConfigurationError):
                analyze_document(self.request)

    def test_text_and_length_are_calculated_from_units(self) -> None:
        request = DocumentAnalysisRequest(filename="sample.txt", file_type=".txt", analysis_units=[DocumentAnalysisUnit(unit_type="paragraph", unit_number=1, text="string")], text="wrong value", text_length=1)
        self.assertEqual(request.text, "string")
        self.assertEqual(request.text_length, 6)

    def test_pdf_rejects_paragraph_units(self) -> None:
        with self.assertRaises(ValidationError):
            DocumentAnalysisRequest(filename="sample.pdf", file_type=".pdf", analysis_units=[DocumentAnalysisUnit(unit_type="paragraph", unit_number=1, text="page text")])

    def test_invalid_analysis_json_is_rejected(self) -> None:
        client = self._client_with_outputs("not-json")
        with patch("app.services.ai_service.settings", self.settings):
            with self.assertRaises(DocumentAnalysisResponseError):
                analyze_document(self.request, client=client)

    def test_invalid_summary_json_is_rejected(self) -> None:
        client = self._client_with_outputs(self._analysis_payload(), "not-json")
        with patch("app.services.ai_service.settings", self.settings):
            with self.assertRaises(DocumentAnalysisResponseError):
                analyze_document(self.request, client=client)

    def test_invalid_validation_json_is_rejected(self) -> None:
        client = self._client_with_outputs(self._analysis_payload(), self._summary_payload(), "not-json", "not-json")
        with patch("app.services.ai_service.settings", self.settings):
            with self.assertRaises(DocumentAnalysisResponseError):
                analyze_document(self.request, client=client)

    def test_whitespace_source_requires_prior_extraction(self) -> None:
        request = DocumentAnalysisRequest(
            filename="empty.txt",
            file_type=".txt",
            analysis_units=[DocumentAnalysisUnit(unit_type="paragraph", unit_number=1, text="   ")],
        )
        with self.assertRaises(DocumentValidationInputError):
            analyze_document(request)
    def test_evidence_in_another_unit_is_rejected(self) -> None:
        analysis = self._analysis_payload()
        analysis["topic"]["evidence"]["unit_number"] = 2
        client = self._client_with_outputs(analysis, self._summary_payload())
        with patch("app.services.ai_service.settings", self.settings):
            with self.assertRaises(DocumentAnalysisResponseError):
                analyze_document(self.request, client=client)

    def test_evidence_allows_whitespace_variations(self) -> None:
        analysis = self._analysis_payload()
        analysis["topic"]["evidence"]["quote"] = "The topic is\nAI document analysis."
        client = self._client_with_outputs(analysis, self._summary_payload(), self._validation_payload())
        with patch("app.services.ai_service.settings", self.settings):
            result = analyze_document(self.request, client=client)
        self.assertEqual(result.topic.content, "AI document analysis")
        self.assertEqual(client.responses.create.call_count, 3)

    def test_analysis_retries_once_when_evidence_is_not_in_source(self) -> None:
        invalid_analysis = self._analysis_payload()
        invalid_analysis["topic"]["evidence"]["quote"] = "Not in the source"
        client = self._client_with_outputs(
            invalid_analysis,
            self._analysis_payload(),
            self._summary_payload(),
            self._validation_payload(),
        )
        with patch("app.services.ai_service.settings", self.settings):
            result = analyze_document(self.request, client=client)
        self.assertEqual(result.topic.content, "AI document analysis")
        self.assertEqual(client.responses.create.call_count, 4)

    def test_validation_retries_once_when_evidence_is_not_in_source(self) -> None:
        invalid_validation = self._validation_payload()
        invalid_validation["issues"][0]["source_evidence"]["quote"] = "Not in the source"
        client = self._client_with_outputs(
            self._analysis_payload(),
            self._summary_payload(),
            invalid_validation,
            self._validation_payload(),
        )
        with patch("app.services.ai_service.settings", self.settings):
            result = analyze_document(self.request, client=client)
        self.assertFalse(result.validation.passed)
        self.assertEqual(client.responses.create.call_count, 4)

    def _client_with_outputs(self, *outputs: str | dict) -> SimpleNamespace:
        responses = [SimpleNamespace(output_text=json.dumps(output) if isinstance(output, dict) else output) for output in outputs]
        return SimpleNamespace(responses=SimpleNamespace(create=Mock(side_effect=responses)))

    def _analysis_payload(self) -> dict:
        evidence = {"unit_type": "paragraph", "unit_number": 1, "quote": "The topic is AI document analysis."}
        return {"topic": {"content": "AI document analysis", "evidence": evidence}, "purpose": {"content": "Testing", "evidence": None}, "background": {"content": "Unknown", "evidence": None}, "key_points": [{"content": "The document describes AI analysis.", "evidence": evidence}], "conclusion_or_requirements": [], "keywords": [{"category": "핵심 개념", "value": "AI document analysis", "evidence": evidence}]}

    def _validation_payload(self) -> dict:
        evidence = {"unit_type": "paragraph", "unit_number": 2, "quote": "The purpose is testing."}
        return {
            "passed": False,
            "issues": [{
                "issue_type": "needs_additional_confirmation",
                "reason": "The source does not provide additional details about the testing purpose.",
                "source_evidence": evidence,
                "human_review_item": "Check whether the purpose needs more detail.",
            }],
            "human_review_items": ["Check whether the purpose needs more detail."],
            "message": "One item needs human review.",
        }
    def _summary_payload(self) -> dict:
        return {"document_overview": "An AI document analysis test document.", "document_purpose": "Testing.", "key_points": ["The topic is AI document analysis."], "conclusion_or_key_message": "AI document analysis is the key message."}
