export type Evidence = {
  unit_type: "page" | "paragraph";
  unit_number: number;
  quote: string;
};

export type AnalysisItem = {
  content: string;
  evidence: Evidence | null;
};

export type KeywordItem = AnalysisItem & {
  category: string;
  value: string;
};

export type DocumentSummary = {
  document_overview: string;
  document_purpose: string;
  key_points: string[];
  conclusion_or_key_message: string;
};

export type ValidationIssue = {
  issue_type:
    | "important_content_omission"
    | "meaning_mismatch"
    | "numbers_and_dates"
    | "conditions_and_exceptions"
    | "stronger_claim"
    | "needs_additional_confirmation";
  reason: string;
  source_evidence: Evidence;
  human_review_item: string;
};

export type DocumentValidationResult = {
  passed: boolean;
  issues: ValidationIssue[];
  human_review_items: string[];
  message: string;
};

export type DocumentAnalysisResponse = {
  filename: string;
  file_type: ".pdf" | ".txt" | ".docx";
  text_length: number;
  topic: AnalysisItem;
  purpose: AnalysisItem;
  background: AnalysisItem;
  key_points: AnalysisItem[];
  conclusion_or_requirements: AnalysisItem[];
  keywords: KeywordItem[];
  summary: DocumentSummary | null;
  validation: DocumentValidationResult | null;
  message: string;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export async function analyzeDocument(file: File): Promise<DocumentAnalysisResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/api/documents/analyze`, {
    method: "POST",
    body: formData,
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof payload?.detail === "string" ? payload.detail : "The document analysis request could not be completed.";
    throw new Error(detail);
  }

  return payload as DocumentAnalysisResponse;
}