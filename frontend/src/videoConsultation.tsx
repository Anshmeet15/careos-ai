import { useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "./icons";
import { post, useResource } from "./live";
import "./videoConsultation.css";

type Doctor = {
  id: number; display_name: string; specialty: string; credentials: string;
  subspecialty: string; experience_years: number | null; has_photo: boolean; demo: boolean;
};
const subjects: Record<string, string> = {
  "General Medicine": "General health",
  Dermatology: "Skin & hair",
  Pediatrics: "Child health",
  Cardiology: "Heart health",
  Endocrinology: "Thyroid & diabetes",
  Radiology: "Scan reports",
};
const endpoint = "hospital/appointments/";

function VideoRequest({ specialty, doctor, close }: { specialty: string; doctor?: Doctor; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [later, setLater] = useState(false);
  const [busy, setBusy] = useState(false);
  const [requestId, setRequestId] = useState<number>();
  const [error, setError] = useState("");
  useEffect(() => {
    const element = ref.current!;
    element.showModal();
    return () => element.close();
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    data.set("mode", "video");
    if (specialty) data.set("specialty", specialty);
    if (doctor) data.set("doctor", String(doctor.id));
    if (later) data.set("preferred", data.get("preferred") + ":00+05:30");
    setBusy(true);
    setError("");
    try {
      const row = await post<{ id: number }>(endpoint, data);
      setRequestId(row.id);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  return <dialog className="vc-dialog" ref={ref} aria-labelledby="vc-title"
    onCancel={e => { e.preventDefault(); if (!busy) close(); }}>
    <div className="lab-shop">
      <div className="vc-heading">
        <h2 id="vc-title">{requestId ? "Request received" : "Video consultation"}</h2>
        <button type="button" disabled={busy} aria-label="Close" onClick={close}>×</button>
      </div>
      <b>{doctor?.display_name || "First available doctor"} · {specialty || "Help me choose"}</b>
      {requestId ? <>
        <p role="status">Request #{requestId} has been sent to reception. They will call to confirm availability, fees and how to join.</p>
        <button className="lab-primary" onClick={close}>Done</button>
      </> : <form onSubmit={submit}>
        <label>Patient name<input name="name" autoComplete="name" maxLength={150} required /></label>
        <label>Mobile number<input name="phone" type="tel" pattern="[0-9]{10}" placeholder="10-digit mobile number" required /></label>
        <label>When would you like to consult?
          <select value={later ? "later" : "first"} onChange={e => setLater(e.target.value === "later")}>
            <option value="first">First available time</option>
            <option value="later">Choose a preferred time</option>
          </select>
        </label>
        {later && <label>Preferred time (IST)<input type="datetime-local" name="preferred" required /></label>}
        <p>Reception will call before booking. No payment is taken here. Live calls are unavailable on this site.</p>
        {error && <p role="alert">{error}</p>}
        <button className="lab-primary" disabled={busy}>{busy ? "Sending…" : "Send video request"}</button>
      </form>}
    </div>
  </dialog>;
}

export function VideoConsultation({ departments }: { departments: { name: string }[] }) {
  const { value, error } = useResource<Doctor[]>(endpoint);
  const doctors = (value || []).filter(d => !["Emergency Medicine", "Critical Care"].includes(d.specialty));
  const specialties = [...new Set([...departments.map(d => d.name), ...doctors.map(d => d.specialty)])].filter(Boolean);
  const [specialty, setSpecialty] = useState("");
  const [query, setQuery] = useState("");
  const [request, setRequest] = useState<{ specialty: string; doctor?: Doctor }>();
  const [all, setAll] = useState(false);
  const results = doctors.filter(d => (!specialty || specialty === d.specialty) &&
    [d.display_name, d.specialty, d.subspecialty, subjects[d.specialty]].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const start = (doctor?: Doctor) => setRequest({ specialty: doctor?.specialty || specialty, doctor });
  return <main id="website-care" className="vc-page hs-wrap">
    <a href="#portal-services">← Back to services</a>
    <section className="vc-hero">
      <div>
        <span><Icon name="video" /> Video consultation</span>
        <h1 id="service-title" tabIndex={-1}>Talk to a doctor<br />from home</h1>
        <p>Choose a specialist or ask reception to find the first available doctor. No account needed.</p>
        <button className="hs-btn" onClick={() => setRequest({ specialty: "" })}>Request a video consultation</button>
        <small>Reception confirms the time and fee. Live calls are unavailable here.</small>
      </div>
      <div className="care-photo" aria-hidden="true" />
    </section>
    <section className="vc-choose">
      <h2>Choose a specialty</h2>
      <div className="vc-topics">
        {["", ...specialties].map(s => {
          const profile = s && doctors.find(d => d.specialty === s && d.has_photo);
          return <button key={s} aria-pressed={s === specialty} onClick={() => {
            setSpecialty(s); setQuery(""); setAll(false);
          }}>
            {profile ? <img alt="" src={`/api/v1/hospital/doctors/${profile.id}/photo/`} /> :
              <span><Icon name={s ? "doctor" : "people"} /></span>}
            <b>{s || "All specialties"}</b><small>{subjects[s] || (s ? "Consultation" : "Browse doctors")}</small>
          </button>;
        })}
      </div>
    </section>
    <section>
      <div className="vc-heading">
        <h2>{specialty || "Find a doctor"}</h2>
        <input type="search" aria-label="Search doctors" placeholder="Search name, specialty or concern" value={query}
          onChange={e => { setQuery(e.target.value); setAll(false); }} />
      </div>
      {error && <p role="alert">The directory is unavailable. You can still request a callback.</p>}
      {!value && !error && <p role="status">Loading specialists…</p>}
      <div className="vc-grid">
        {results.slice(0, all ? results.length : 4).map(d => <article key={d.id}>
          {d.has_photo && <img alt="" loading="lazy" src={`/api/v1/hospital/doctors/${d.id}/photo/`} />}
          <div><h3>{d.display_name}</h3><b>{d.specialty}</b>
            <p>{[d.credentials, d.experience_years != null && d.experience_years + " years of experience"].filter(Boolean).join(" · ")}</p>
            {d.subspecialty && <p>{d.subspecialty}</p>}
            {d.demo && <small>Fictional demo profile</small>}
          </div>
          <button className="hs-btn" onClick={() => start(d)}>Request consultation</button>
        </article>)}
      </div>
      {value && !results.length && <p role="status">No matching profiles. Ask reception to check availability.</p>}
      <div className="vc-links">
        {results.length > 4 && <button onClick={() => setAll(!all)}>{all ? "Show fewer doctors" : "View all " + results.length + " doctors"}</button>}
        <button onClick={() => start()}>{specialty ? "Request " + specialty + " consultation" : "Let reception choose a doctor"} →</button>
      </div>
    </section>
    <section>
      <h2>How it works</h2>
      <ol className="vc-steps">
        <li><b>Choose your doctor</b><p>Browse specialties or let reception help you choose.</p></li>
        <li><b>Send your request</b><p>Share a mobile number and your preferred time.</p></li>
        <li><b>Confirm by phone</b><p>Reception checks availability and explains how to join if a video visit is available.</p></li>
      </ol>
    </section>
    <section>
      <h2>Common questions</h2>
      <details><summary>Can I start a call immediately?</summary><p>This page sends a request to reception. It cannot connect a live call or guarantee a response time.</p></details>
      <details><summary>How much will it cost?</summary><p>Reception confirms the fee before booking. There is no online charge for this request.</p></details>
      <details><summary>Can I book a clinic visit instead?</summary><p>Yes. <a href="#portal-service-appointments">Request an in-person appointment</a>.</p></details>
    </section>
    {request && <VideoRequest {...request} close={() => setRequest(undefined)} />}
  </main>;
}
