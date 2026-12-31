import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "bootstrap/dist/css/bootstrap.min.css";
import "bootstrap-icons/font/bootstrap-icons.css";
import "@fontsource-variable/inter";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";
import "./styles/tracora.css";
import "bootstrap/js/dist/dropdown";
import { initUi } from "./scripts/ui.js";
import App from "./App";

// Vanilla-JS behaviours (sidebar, copy, table filter, password meter, idle timer)
initUi();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
