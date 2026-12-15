import { useEffect, useRef, useState, type FormEvent } from "react";
import { post, request } from "./live";

export type AmbulanceConfig = {
  enabled: boolean; phone: string; address: string; hospital_name: string; support_24h: boolean;
};
export type AmbulanceState = {
  reference: string;
  status: string;
  history: { status: string; at: string }[];
  assignment?: { vehicle: string; driver: string; driver_phone: string };
};

export const ambulanceStatuses: Record<string, string> = {
  received: "Request Received", pending: "Pending Confirmation", assigned: "Ambulance Assigned",
  dispatched: "Ambulance Dispatched", arrived: "Reached Pickup Location", picked_up: "Patient Picked Up",
  unavailable: "No Ambulance Available",
};
const emergencyTypes = ["Accident / Trauma", "Cardiac Emergency", "Breathing Difficulty",
  "Critical Patient", "Pregnancy Emergency", "Other"];
const storageKey = "careos-ambulance-tracking";
const attemptKey = "careos-ambulance-attempt";
const intakePath = "hospital/ambulance/";
const pollInterval = 5000;

function requestToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

export function ambulanceMap(pickup: string) {
  return "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(pickup);
}

export function useAmbulanceConfig() {
  const [data, setData] = useState<AmbulanceConfig>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    request<AmbulanceConfig>(intakePath, { signal: controller.signal })
      .then(setData, () => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, []);
  return { data, error };
}

export function AmbulanceForm({ config, failed, call }: { config?: AmbulanceConfig; failed: boolean; call: string }) {
  const [token, setToken] = useState(() => sessionStorage.getItem(storageKey) ?? sessionStorage.getItem(attemptKey) ?? "");
  const [tracking, setTracking] = useState(() => Boolean(sessionStorage.getItem(storageKey)));
  const [state, setState] = useState<AmbulanceState>();
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!tracking || !token || state?.status === "picked_up" || state?.status === "unavailable") return;
    let active = true;
    let timer: number;
    const refresh = async () => {
      try {
        const next = await post<AmbulanceState>(intakePath + "status/", { token });
        if (active) { setState(next); setError(""); }
      } catch {
        if (active) setError("Status could not be refreshed. Keep this page open or call for help.");
      }
      if (active) timer = window.setTimeout(refresh, pollInterval);
    };
    void refresh();
    return () => { active = false; clearTimeout(timer); };
  }, [tracking, token, state?.status]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const key = token || requestToken();
      setToken(key);
      sessionStorage.setItem(attemptKey, key);
      const data = Object.fromEntries(new FormData(event.currentTarget));
      for (const field of ["phone", "alternate_phone"]) {
        data[field] = String(data[field]).replace(/[\s().-]/g, "");
      }
      const response = await post<AmbulanceState>(intakePath, { ...data, token: key });
      sessionStorage.setItem(storageKey, key);
      sessionStorage.removeItem(attemptKey);
      setState(response);
      setTracking(true);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The request could not be sent. Retry or call emergency services.");
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }

  const canSubmit = config?.enabled && !tracking;
  return <section className="emergency-card ambulance-panel" id="ambulance-request" aria-labelledby="ambulance-title">
    <h2 id="ambulance-title" tabIndex={-1}>Request an ambulance</h2>
    {tracking ? <>
      {!state && !error && <p role="status">Loading request status…</p>}
      {state && <>
        <p><strong>Emergency Request ID</strong> <span className="ambulance-reference">EM-{state.reference}</span></p>
        <p className="ambulance-status" role="status">{ambulanceStatuses[state.status]}</p>
        {["received", "pending"].includes(state.status) && <p>The hospital has not confirmed an ambulance yet. Call if you need immediate help.</p>}
        {state.status === "unavailable" && <p>No ambulance is available for this request. Call for immediate help.</p>}
        {state.assignment && <p><strong>Ambulance {state.assignment.vehicle}</strong> · {state.assignment.driver} · <a href={"tel:" + state.assignment.driver_phone}>{state.assignment.driver_phone}</a></p>}
        <ol className="ambulance-history">{state.history.map(({ status, at }, index) => <li key={index}>{ambulanceStatuses[status]} · <time dateTime={at}>{new Date(at).toLocaleString()}</time></li>)}</ol>
      </>}
      <a className="hs-btn emergency-call" href={call}>Call Emergency</a>
      {(!state || ["picked_up", "unavailable"].includes(state.status)) && <button className="hs-btn hs-outline" type="button" onClick={() => {
        sessionStorage.removeItem(storageKey);
        setToken(""); setTracking(false); setState(undefined); setError("");
      }}>Start a new request</button>}
    </> : canSubmit ? <form onSubmit={submit} className="ambulance-form">
      <p>Staff must confirm the request. For immediate help, <a href={call}>call emergency services</a>.</p>
      <div className="ambulance-grid">
        <label>Patient full name<input name="name" autoComplete="name" maxLength={150} required /></label>
        <label>Contact phone<input name="phone" type="tel" autoComplete="tel" maxLength={25} required /></label>
        <label>Emergency type<select name="emergency_type" required><option value="">Select an emergency type</option>{emergencyTypes.map((type) => <option key={type}>{type}</option>)}</select></label>
        <label>Pickup address<input name="address" autoComplete="street-address" maxLength={300} required /></label>
        <label>Area / City / Pincode<input name="locality" maxLength={150} required /></label>
        <label>Alternate phone (optional)<input name="alternate_phone" type="tel" maxLength={25} /></label>
      </div>
      <button className="hs-btn emergency-call" type="submit" disabled={busy}>{busy ? "Sending request…" : "REQUEST AMBULANCE NOW"}</button>
    </form> : <p role="status">{!config && !failed ? "Checking online requests…" : "Online requests are unavailable. Call emergency services for help."} <a href={call}>Call Emergency</a></p>}
    {error && <p className="error" role="alert">{error}</p>}
  </section>;
}
