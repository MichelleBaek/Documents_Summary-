type FileUploadProps = {
  file: File | null;
  disabled: boolean;
  onChange: (file: File | null) => void;
};

export function FileUpload({ file, disabled, onChange }: FileUploadProps) {
  return (
    <label className={`upload-dropzone ${disabled ? "is-disabled" : ""}`}>
      <input
        type="file"
        accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
        disabled={disabled}
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
      <span className="upload-icon" aria-hidden="true">FILE</span>
      <span className="upload-title">Select a document to analyze</span>
      <span className="upload-description">One PDF, DOCX, or TXT file (up to 50 MB)</span>
      {file && <span className="upload-selected">Selected: {file.name}</span>}
    </label>
  );
}