import { applyDisplay } from "./lib/display";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

applyDisplay();
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

// PWA: offline app shell (never caches the API). Only in production builds.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => { /* app still works */ }); });
}
