import { useState } from "react";

import { AnalysisResult } from "../components/AnalysisResult";
import { FileUpload } from "../components/FileUpload";
import { ProcessingStatus } from "../components/ProcessingStatus";
import { analyzeDocument, type DocumentAnalysisResponse } from "../services/api";

type ScreenState = "upload" | "processing" | "result" | "error";

function formatFileSize(size: number) {
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

export function AnalyzePage() {
  const [file, setFile] = useState<File | null>(null);
  const [screen, setScreen] = useState<ScreenState>("upload");
  const [result, setResult] = useState<DocumentAnalysisResponse | null>(null);
  const [error, setError] = useState("");

  const reset = () => {
    setFile(null);
    setResult(null);
    setError("");
    setScreen("upload");
  };

  const handleAnalyze = async () => {
    if (!file) return;
    setScreen("processing");
    setError("");
    try {
      setResult(await analyzeDocument(file));
      setScreen("result");
    } catch (caughtError) {
      setError(caughtError instanceof Error ? caughtError.message : "An unexpected error occurred.");
      setScreen("error");
    }
  };

  return (
    <main className="app-shell">
      <header className="hero">
        <p>AI DOCUMENT REVIEW</p>
        <h1>Document Analysis & Summary</h1>
        <span>Upload one file to receive analysis, summary, and source-based validation.</span>
      </header>

      {screen === "upload" && (
        <section className="upload-card">
          <h2>Upload document</h2>
          <FileUpload file={file} disabled={false} onChange={setFile} />
          {file && <div className="selected-file"><span>File information</span><strong>{file.name}</strong><small>{formatFileSize(file.size)}</small></div>}
          <button className="primary-button" onClick={handleAnalyze} disabled={!file}>Analyze & Summary</button>
        </section>
      )}

      {screen === "processing" && <ProcessingStatus />}
      {screen === "result" && result && <><AnalysisResult result={result} /><button className="secondary-button" onClick={reset}>Analyze another document</button></>}
      {screen === "error" && <section className="status-card error"><div><h2>Unable to process the document</h2><p>{error}</p><button className="primary-button" onClick={reset}>Back to upload</button></div></section>}
    </main>
  );
}