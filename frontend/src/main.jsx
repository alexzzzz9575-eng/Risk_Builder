import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import RiskAssessments from "./RiskAssessments.jsx";
import RiskBuilder from "./RiskBuilder.jsx";
import "./styles.css";

function Root() {
  const path = window.location.pathname;
  if (path === "/builder" || path.startsWith("/builder/")) return <RiskBuilder />;
  if (path === "/assessments" || path.startsWith("/assessments/")) return <RiskAssessments />;
  return <App />;
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Root />
  </StrictMode>
);
