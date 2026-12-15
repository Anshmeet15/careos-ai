import { useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "./icons";
import { post, useResource } from "./live";
import type { PatientDoctor } from "./patientPortal";
import "./videoConsultation.css";

type Department = { id: number; name: string };
type Doctor = PatientDoctor;
const endpoint = "hospital/appointments/";
const time = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
});

function availability(doctor?: Doctor) {
  if (!doctor) return "Reception will check the available doctors.";
  if (doctor.next_opening) return `Next clinic opening: ${time.format(new Date(doctor.next_opening))} IST. Reception confirms video availability.`;
  return doctor.next_opening === null ? "No upcoming clinic opening is listed. Ask reception to check video availability."
    : "This doctor has no public schedule. Reception will check video availability.";
}

function VideoRequest({ doctors, departments, department, doctor, close }: {
  doctors: Doctor[]; departments: Department[]; department: number; doctor?: Doctor; close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [unit, setUnit] = useState(department || doctor?.department || 0);
  const [doctorId, setDoctor] = useState(doctor?.id || 0);
  const [timing, setTiming] = useState("first");
  const options = unit ? doctors.filter((item) => item.department === unit) : doctors;
  const picked = options.find((item) => item.id === doctorId);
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
    if (unit) data.set("department", String(unit));
    if (picked) data.set("doctor", String(picked.id));
    if (timing === "next" && picked?.next_opening) data.set("preferred", picked.next_opening);
    if (timing === "later") data.set("preferred", data.get("preferred") + ":00+05:30");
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
      {requestId ? <>
        <p role="status">Request #{requestId} has been sent to reception. They will call to confirm availability, fees and how to join.</p>
        <button className="lab-primary" onClick={close}>Done</button>
      </> : <form onSubmit={submit}>
        <label>Department<select value={unit} onChange={e => {
          setUnit(Number(e.target.value)); setDoctor(0); setTiming("first");
        }}>
          <option value={0}>Any department</option>
          {departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <label>Doctor<select value={doctorId} onChange={e => { setDoctor(Number(e.target.value)); setTiming("first"); }}>
          <option value={0}>Let reception choose</option>
          {options.map(item => <option key={item.id} value={item.id}>{item.display_name}</option>)}
        </select></label>
        {!options.length && <p role="status">No listed doctors for this department. Reception can help.</p>}
        <p className="vc-availability">{availability(picked)}</p>
        <label>Patient name<input name="name" autoComplete="name" maxLength={150} required /></label>
        <label>Mobile number<input name="phone" type="tel" pattern="[0-9]{10}" placeholder="10-digit mobile number" required /></label>
        <label>When would you like to consult?
          <select value={timing} onChange={e => setTiming(e.target.value)}>
            <option value="first">Ask reception for the first available time</option>
            {picked?.next_opening && <option value="next">Request the next listed clinic opening</option>}
            {picked?.next_opening === undefined && <option value="later">Suggest a preferred time</option>}
          </select>
        </label>
        {timing === "later" && <label>Preferred time (IST)<input type="datetime-local" name="preferred" required /></label>}
        <p>Reception will call before booking. No payment is taken here. Live calls are unavailable on this site.</p>
        {error && <p role="alert">{error}</p>}
        <button className="lab-primary" disabled={busy}>{busy ? "Sending…" : "Send video request"}</button>
      </form>}
    </div>
  </dialog>;
}

export function VideoConsultation({ departments, onlineRequests }: {
  departments: Department[];
  onlineRequests: boolean;
}) {
  const [revision, refresh] = useState(0);
  const { value, error } = useResource<Doctor[]>(endpoint, revision);
  const choices = departments.filter(item => !["Emergency Medicine", "Critical Care"].includes(item.name));
  const doctors = (value ?? []).filter(item => item.department
    ? choices.some(department => department.id === item.department)
    : !["Emergency Medicine", "Critical Care"].includes(item.specialty));
  const [department, setDepartment] = useState(0);
  const [query, setQuery] = useState("");
  const [request, setRequest] = useState<{ department: number; doctor?: Doctor }>();
  const [all, setAll] = useState(false);
  const departmentName = choices.find(item => item.id === department)?.name;
  const results = doctors.filter(item => (!department || item.department === department) &&
    [item.display_name, item.specialty, item.subspecialty].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  function start(doctor?: Doctor) {
    refresh(value => value + 1);
    setRequest({ department, doctor });
  }
  return <main id="website-care" className="vc-page hs-wrap">
    <a href="#portal-services">← Back to services</a>
    <section className="vc-hero">
      <div>
        <span><Icon name="video" /> Video consultation</span>
        <h1 id="service-title" tabIndex={-1}>Talk to a doctor<br />from home</h1>
        <p>Choose a specialist or ask reception to find the first available doctor. No account needed.</p>
        {onlineRequests ? <>
          <button className="hs-btn" onClick={() => start()}>Request a video consultation</button>
          <small>Reception confirms the time and fee.</small>
        </> : <>
          <p role="status">Online video requests are currently unavailable.</p>
          <a className="hs-btn" href="#portal-contact">Hospital contact details</a>
        </>}
      </div>
      <div className="care-photo" aria-hidden="true" />
    </section>
    <section className="vc-choose" aria-labelledby="vc-find">
      <h2 id="vc-find">Find a doctor for video consultation</h2>
      <div className="vc-filters">
        <label>Department<select value={department} onChange={e => { setDepartment(Number(e.target.value)); setAll(false); }}>
          <option value={0}>All departments</option>
          {choices.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <label>Search doctors<input type="search" placeholder="Search name or specialty" value={query}
          onChange={e => { setQuery(e.target.value); setAll(false); }} /></label>
        {(department !== 0 || query) && <button className="hs-btn hs-outline" onClick={() => {
          setDepartment(0); setQuery(""); setAll(false);
        }}>Clear filters</button>}
      </div>
      {error && <p role="alert">The directory is unavailable. You can still request a callback.</p>}
      {!value && !error && <p role="status">Loading specialists…</p>}
      <div className="vc-grid">
        {results.slice(0, all ? results.length : 3).map(d => <article key={d.id}>
          {d.has_photo && <img alt="" loading="lazy" src={`/api/v1/hospital/doctors/${d.id}/photo/`} />}
          <div><h3><a href={"#portal-doctor-" + d.id}>{d.display_name}</a></h3><b>{d.specialty}</b>
            {d.credentials && <p>{d.credentials}</p>}
            <p className="vc-availability">{availability(d)}</p>
            {d.demo && <small>Fictional demo profile</small>}
          </div>
          {onlineRequests && <button className="hs-btn" onClick={() => start(d)}>Request consultation</button>}
        </article>)}
      </div>
      {value && !results.length && <p role="status">No matching profiles. Ask reception to check availability.</p>}
      <div className="vc-links">
        {results.length > 3 && <button onClick={() => setAll(!all)}>{all ? "Show fewer doctors" : "View all " + results.length + " doctors"}</button>}
        {onlineRequests && <button onClick={() => start()}>{departmentName ? "Request " + departmentName + " consultation" : "Let reception choose a doctor"} →</button>}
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
    {request && <VideoRequest {...request} doctors={doctors} departments={choices} close={() => setRequest(undefined)} />}
  </main>;
}
