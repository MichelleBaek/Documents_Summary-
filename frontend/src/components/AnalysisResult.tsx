import type { AnalysisItem, DocumentAnalysisResponse, Evidence, ValidationIssue } from "../services/api";

const issueLabels: Record<ValidationIssue["issue_type"], string> = {
  important_content_omission: "Important content omission",
  meaning_mismatch: "Meaning mismatch",
  numbers_and_dates: "Numbers and dates",
  conditions_and_exceptions: "Conditions and exceptions",
  stronger_claim: "Stronger claim than source",
  needs_additional_confirmation: "Needs additional confirmation",
};

function EvidenceView({ evidence }: { evidence: Evidence | null }) {
  if (!evidence) return <p className="muted">No source evidence was returned.</p>;
  const label = evidence.unit_type === "page" ? "Page" : "Paragraph";
  return <blockquote className="evidence"><strong>{label} {evidence.unit_number}</strong><span>{evidence.quote}</span></blockquote>;
}

function AnalysisItemView({ item }: { item: AnalysisItem }) {
  return <div className="analysis-item"><p>{item.content}</p><EvidenceView evidence={item.evidence} /></div>;
}

export function AnalysisResult({ result }: { result: DocumentAnalysisResponse }) {
  const validation = result.validation;
  return (
    <div className="result-stack">
      <section className="result-card"><h2>Document information</h2><dl className="document-details"><div><dt>File name</dt><dd>{result.filename}</dd></div><div><dt>File type</dt><dd>{result.file_type}</dd></div><div><dt>Extracted text length</dt><dd>{result.text_length.toLocaleString()} characters</dd></div></dl></section>
      <section className="result-card">
        <h2>Analysis result</h2>
        <div className="analysis-grid"><div><h3>Topic</h3><AnalysisItemView item={result.topic} /></div><div><h3>Purpose</h3><AnalysisItemView item={result.purpose} /></div><div><h3>Background</h3><AnalysisItemView item={result.background} /></div></div>
        <h3>Key points</h3><ul className="item-list">{result.key_points.map((item, index) => <li key={index}><AnalysisItemView item={item} /></li>)}</ul>
        <h3>Conclusion or requirements</h3><ul className="item-list">{result.conclusion_or_requirements.map((item, index) => <li key={index}><AnalysisItemView item={item} /></li>)}</ul>
        <h3>Keywords</h3><div className="keywords">{result.keywords.map((keyword, index) => <span key={index}><b>{keyword.category}</b> {keyword.value}</span>)}</div>
      </section>
      {result.summary && <section className="result-card accent-card"><h2>Summary result</h2><h3>Document overview</h3><p>{result.summary.document_overview}</p><h3>Document purpose</h3><p>{result.summary.document_purpose}</p><h3>Key points</h3><ul>{result.summary.key_points.map((point, index) => <li key={index}>{point}</li>)}</ul><h3>Conclusion or key message</h3><p>{result.summary.conclusion_or_key_message}</p></section>}
      {validation && <section className={`result-card validation-card ${validation.passed ? "passed" : "needs-review"}`}>
        <div className="section-heading"><div><h2>Validation result</h2><p>{validation.message}</p></div><span className="validation-badge">{validation.passed ? "Passed" : "Review needed"}</span></div>
        {validation.issues.length === 0 ? <p>No issues requiring review were returned.</p> : <ul className="issue-list">{validation.issues.map((issue, index) => <li key={index}><h3>{issueLabels[issue.issue_type]}</h3><p><b>Reason:</b> {issue.reason}</p><EvidenceView evidence={issue.source_evidence} /><p><b>Human review:</b> {issue.human_review_item}</p></li>)}</ul>}
        {validation.human_review_items.length > 0 && <><h3>Additional human review items</h3><ul>{validation.human_review_items.map((item, index) => <li key={index}>{item}</li>)}</ul></>}
      </section>}
    </div>
  );
}