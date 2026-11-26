import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

async function getStatus(endpoint, signal) {
  const response = await fetch(`/api/v1/${endpoint}/`, {
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(6000)]),
  });
  const body = await response.json();
  return { code: response.status, status: body.status, database: body.database };
}

function App() {
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState(null);
  const checking = status === null;

  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([
      getStatus("health", controller.signal),
      getStatus("ready", controller.signal),
    ]).then(([health, readiness]) => {
      if (controller.signal.aborted) return;

      const backend = health.value?.code === 200 && health.value.status === "ok";
      const database = readiness.value;
      let databaseLabel = "Unknown";
      if (database?.code === 200 && database.database === "ok") {
        databaseLabel = "Ready";
      } else if (database?.code === 503 && database.database === "unavailable") {
        databaseLabel = "Unavailable";
      }
      setStatus({ backend: backend ? "Online" : "Unreachable", database: databaseLabel });
    });
    return () => controller.abort();
  }, [attempt]);

  function refresh() {
    setStatus(null);
    setAttempt((previous) => previous + 1);
  }

  return (
    <>
      <header>
        <img src="/icons/careos-192.png" width="36" height="36" alt="" />
        <span>CareOS AI</span>
      </header>
      <main>
        <h1>System status</h1>
        <section aria-label="Service checks">
          <dl aria-live="polite" aria-busy={checking}>
            <div>
              <dt>Backend API</dt>
              <dd>{status?.backend ?? "Checking…"}</dd>
            </div>
            <div>
              <dt>PostgreSQL</dt>
              <dd>{status?.database ?? "Checking…"}</dd>
            </div>
          </dl>
          <button type="button" onClick={refresh} disabled={checking}>
            Check again
          </button>
        </section>
      </main>
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch((error) => {
    console.warn("Could not register the CareOS AI service worker.", error.name);
  });
}
