import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { DiscoveryApp } from "./discovery/DiscoveryApp";
import { AccountApp } from "./auth/AccountApp";
import { accountsEnabled, appBase } from "./auth/runtime";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter basename={appBase}>
      {accountsEnabled ? <AccountApp /> : <DiscoveryApp />}
    </BrowserRouter>
  </StrictMode>,
);
