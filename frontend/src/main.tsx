import { PublicStation } from "./operations";
import { serviceFor, serviceHash } from "./patientPortal";
import { HospitalLanding, isPortalSection } from "./hospitalLanding";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Icon, type IconName } from "./icons";
import { LiveApp } from "./live";
import { CareOSMark, careosMarkUrl } from "./branding";
import "./styles.css";
import "./theme.css";

const navigation: [string, IconName][] = [
  ["Dashboard", "home"], ["Front Desk", "person"], ["Patients", "people"], ["Appointments", "calendar"],
  ["Doctor Desk", "doctor"], ["Laboratory", "lab"], ["Pharmacy", "pill"], ["Billing", "billing"],
  ["Beds & IPD", "bed"], ["Inventory", "box"], ["Reports", "bars"], ["AI Tools", "sparkle"],
];
const metrics: [string, number, IconName][] = [
  ["Appointments", 86, "calendar"], ["Waiting", 14, "people"], ["Admitted", 32, "bed"], ["Reports Pending", 8, "file"],
];
const visits = [
  { token: "A001", name: "A. Kumar", number: "UH0008721", details: "M, 45 yrs", doctor: "Dr. S. Sharma", status: "Waiting" },
  { token: "A002", name: "R. Devi", number: "UH0008746", details: "F, 38 yrs", doctor: "Dr. P. Mehta", status: "In Consultation" },
  { token: "A003", name: "M. Singh", number: "UH0008752", details: "M, 62 yrs", doctor: "Dr. S. Sharma", status: "Waiting" },
];
const actions: [string, IconName][] = [
  ["Register Patient", "addPerson"], ["Book Appointment", "calendar"], ["Start Encounter", "doctor"],
];

function Dashboard() {
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [signedOut, setSignedOut] = useState(false);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && input.current) {
        event.preventDefault();
        input.current.focus();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);

  if (signedOut) return <main className="preview-ended">
    <h1>Dashboard preview closed</h1>
    <button className="action primary" onClick={() => setSignedOut(false)}>Reopen preview</button>
  </main>;

  const matches = visits.filter((visit) => [visit.token, visit.name, visit.number]
    .some((value) => value.toLowerCase().includes(query.trim().toLowerCase())));

  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><CareOSMark /><span>CareOS <em>AI</em></span></div>
      <nav aria-label="Hospital modules">
        {navigation.map(([label, icon], index) => index === 0
          ? <a key={label} className="nav-item current" href="#dashboard" aria-current="page"><Icon name={icon} />{label}</a>
          : <span className="nav-item" key={label}><Icon name={icon} />{label}</span>)}
      </nav>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <label className="search">
          <Icon name="search" /><span className="sr-only">Search synthetic patients by name, UHID, or token</span>
          <input ref={input} type="search" value={query} onChange={(event) => setQuery(event.target.value)}
            aria-keyshortcuts="Control+K Meta+K" placeholder="Search patient by name, UHID, or token…" />
          <kbd>Ctrl + K</kbd>
        </label>
        <span className="preview-label"><i aria-hidden="true" /> Synthetic preview</span>
        <span className="language" title="Display language in the visual preview">EN / हिन्दी <Icon name="chevron" /></span>
        <span className="notifications" title="Notifications preview"><Icon name="bell" /></span>
        <button className="account" title="Close the synthetic dashboard preview" onClick={() => { setQuery(""); setSignedOut(true); }}>
          <span><Icon name="person" /></span> Sign out
        </button>
      </header>
      <main id="dashboard">
        <div className="heading">
          <h1>Hospital Dashboard</h1>
          <time dateTime="2025-01-23"><Icon name="calendar" />Thu, 23 Jan 2025</time>
        </div>
        <section className="metrics" aria-label="Synthetic hospital summary">
          {metrics.map(([label, value, icon]) => <div className="metric" key={label}>
            <span className="metric-icon"><Icon name={icon} /></span>
            <div><span>{label}</span><strong>{value}</strong></div>
          </div>)}
        </section>
        <div className="overview">
          <section className="panel queue" aria-labelledby="queue-title">
            <h2 id="queue-title">OPD Queue</h2>
            <table>
              <thead><tr>{["Token", "Patient", "Doctor", "Status"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
              <tbody>{matches.map((visit) => <tr key={visit.token}>
                <td><span className="token">{visit.token}</span></td>
                <td><strong>{visit.name}</strong><small>UHID: {visit.number} | {visit.details}</small></td>
                <td><strong>{visit.doctor}</strong><small>General Medicine</small></td>
                <td><span className={visit.status === "Waiting" ? "status waiting" : "status consulting"}>{visit.status}</span></td>
              </tr>)}</tbody>
            </table>
            {!matches.length && <p role="status">No synthetic patients match your search.</p>}
          </section>
          <section className="panel quick" aria-labelledby="quick-title">
            <h2 id="quick-title">Quick Actions</h2>
            <div className="quick-list">
              {actions.map(([label, icon], index) => <button className={index === 0 ? "action primary" : "action"}
                title="Available after workflow integration" disabled key={label}><Icon name={icon} />{label}</button>)}
            </div>
          </section>
        </div>
        <section className="panel notes" aria-labelledby="notes-title">
          <div className="notes-header">
            <h2 id="notes-title"><Icon name="sparkle" /> AI Doctor Notes</h2>
            <span className="notes-badge"><Icon name="mic" /> Local AI · Pending</span>
            <span className="translation">Translation <span>Hindi → English <Icon name="chevron" /></span></span>
          </div>
          <label className="note-input"><span className="note-icon"><Icon name="mic" /></span><span className="sr-only">Synthetic note preview</span>
            <textarea readOnly placeholder="Speak or type clinical notes… (e.g., history, examination, diagnosis, plan)" />
          </label>
          <div className="note-actions">
            <button className="action primary" title="Voice transcription is outside the rebuild scope" disabled><Icon name="file" /> Transcribe Draft</button>
            <button className="action" title="Text-to-speech is outside the rebuild scope" disabled><Icon name="volume" /> Read Aloud</button>
          </div>
          <p className="notice"><span aria-hidden="true">ⓘ</span> AI output requires staff review.</p>
        </section>
      </main>
    </div>
  </div>;
}

const params = new URLSearchParams(window.location.search);
const preview = params.get("preview") === "1";
const launching = params.get("crm") === "1" && params.get("launch") === "1";
if (launching) {
  params.delete("launch");
  window.history.replaceState({ careosSignInRequired: true }, "", `?${params}${window.location.hash}`);
}
// Preserve bookmarked patient links while keeping every user service on the website.
const legacyPatient = params.get("patient") === "1";
const existing = legacyPatient && params.get("access") === "existing";
if (legacyPatient && !existing && !preview && !params.has("station")) {
  const target = serviceHash(location.hash.slice(1));
  const fallback = params.get("access") === "new" ? serviceHash("appointments") : "#portal-services";
  history.replaceState(null, "", "/" + (serviceFor(target) ? target : fallback));
}
const crm = !legacyPatient && (params.get("crm") === "1" || Boolean(location.hash && !isPortalSection(location.hash)));
const favicon = document.createElement("link");
favicon.rel = "icon";
favicon.type = "image/png";
favicon.href = careosMarkUrl;
document.head.append(favicon);

createRoot(document.getElementById("root")!).render(
  params.has("station") ? <PublicStation params={params} /> : preview ? <Dashboard /> : existing ? <PatientChart/> : crm ? <LiveApp
    launched={params.get("crm") === "1"}
    requireSignIn={Boolean(window.history.state?.careosSignInRequired)}
  /> : <HospitalLanding />,
);

import { PatientChart } from "./patientChart";

import "./design.css";
