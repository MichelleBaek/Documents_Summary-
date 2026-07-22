import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { AnalyzePage } from "./pages/AnalyzePage";
import "./styles/app.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AnalyzePage />
  </StrictMode>,
);