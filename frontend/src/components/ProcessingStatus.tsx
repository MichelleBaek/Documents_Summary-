export function ProcessingStatus() {
  return (
    <section className="status-card processing" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <div>
        <h2>Analyzing your document</h2>
        <p>Validation, text extraction, analysis, summary, and verification are running in order.</p>
      </div>
    </section>
  );
}