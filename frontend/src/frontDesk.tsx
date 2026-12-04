import type { Enquiry } from "./enquiries";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon, type IconName } from "./icons";
import { post, useResource } from "./live";
import { AppointmentDateFields, Data, Form, scheduledAt, status, type Patient, type Props, type Visit } from "./workflow";

const day = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "Asia/Kolkata" });
const dateTime = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });
const time = new Intl.DateTimeFormat("en-GB", { timeStyle: "short", timeZone: "Asia/Kolkata" });

type Directory = {
  records: (Patient & { last_visit: string | null; next_appointment: string | null })[];
  page: number; pages: number; total: number;
};
type Profile = {
  patient: Patient; timeline: { id: string; at: string; label: string; detail?: string }[];
  reports: { id: number; name: string; released_at: string; has_report: boolean }[];
};

export function Drawer({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  return <dialog ref={dialog} className="drawer" aria-labelledby="drawer-title" onCancel={(event) => {
    event.preventDefault();
    close();
  }}>
    <div className="section-header"><h2 id="drawer-title">{title}</h2>
      <button type="button" className="action" onClick={close}>Close</button></div>
    {children}
  </dialog>;
}

function Registration({ scope, open, refresh, close, intent }: Props & { close: () => void }) {
  const enquiryId = /^enquiry-(\d+)$/.exec(intent ?? "")?.[1];
  const enquiry = useResource<Enquiry>(enquiryId ? scope + `enquiries/${enquiryId}/` : null);
  const bookingIntent = (patientId: number) => `patient-${patientId}${enquiryId ? `-enquiry-${enquiryId}` : ""}`;
  const [matches, setMatches] = useState<Patient[]>([]);
  const [review, setReview] = useState<Patient>();
  const [checked, setChecked] = useState("");
  const [saved, setSaved] = useState<Patient>();
  return <Drawer title={saved ? "Patient registered" : "New patient"} close={close}>
    {enquiryId && !enquiry.value ? <Data state={enquiry}>{() => null}</Data> : saved ? <>
      <p role="status">{saved.name} · P-{saved.id}</p>
      <div className="row-actions">
        <button className="action primary" onClick={() => open("appointments", bookingIntent(saved.id))}>Book appointment</button>
        <button className="action" onClick={() => open("patients", `profile-${saved.id}`)}>Open profile</button>
      </div>
    </> : <Form label={matches.length ? "Register as a new patient" : "Register patient"} submit={async (data) => {
      const values = Object.fromEntries(data);
      const signature = JSON.stringify(values);
      if (signature !== checked) {
        const records = await post<Patient[]>(scope + "patient-duplicates/", values);
        setChecked(signature);
        setMatches(records);
        setReview(undefined);
        if (records.length) return "";
      }
      setSaved(await post<Patient>(scope + "patients/", values));
      refresh();
      return "";
    }}>
      <label>Patient name<input name="name" required maxLength={150} defaultValue={enquiry.value?.name} autoFocus onChange={() => { setMatches([]); setChecked(""); }} /></label>
      <label>Date of birth<input name="birth_date" type="date" required onChange={() => { setMatches([]); setChecked(""); }} /></label>
      <label>Phone (optional)<input name="phone" type="tel" maxLength={30} defaultValue={enquiry.value?.phone} onChange={() => { setMatches([]); setChecked(""); }} /></label>
      {!!matches.length && <div className="match-notice">
        <p role="status">Possible matches found. Review them before registering. Patients can share a phone number.</p>
        <ul>{matches.map((record) => <li key={record.id}>
          <button type="button" className="text-action" onClick={() => setReview(record)}>{record.name} · P-{record.id}</button>
        </li>)}</ul>
        {review && <div className="match-detail">
          <strong>{review.name} · P-{review.id}</strong>
          <p>Date of birth {review.birth_date} · Phone {review.phone || "—"}</p>
          <button type="button" className="action" onClick={() => open("patients", `profile-${review.id}`)}>Open existing profile</button>
          {enquiryId && <button type="button" className="action" onClick={() => open("appointments", bookingIntent(review.id))}>Book existing patient</button>}
        </div>}
      </div>}
    </Form>}
  </Drawer>;
}

function PortalAccess({ scope, id }: { scope: string; id: number }) {
  const [revision, refresh] = useState(0);
  const path = scope + `patients/${id}/portal-account/`;
  const access = useResource<{ account: { username: string; active: boolean } | null }>(path, revision);
  return <section className="panel profile-card" aria-label="Patient portal access">
    <h2>Patient portal access</h2>
    <Data state={access}>{({ account }) => account ? <>
      <p role="status">Portal access {account.active ? "active" : "inactive"}.</p>
      <p>Patient username <strong>{account.username}</strong></p>
    </> : <>
      <p>This patient has no portal account.</p>
      <Form label="Create portal account" reset submit={async (data) => {
        await post(path, Object.fromEntries(data));
        refresh((previous) => previous + 1);
        return "Portal account created.";
      }}>
        <label>Patient username<input name="username" maxLength={150} required autoComplete="off" /></label>
        <label>Initial password<input type="password" name="password" required maxLength={1024} autoComplete="new-password" /></label>
      </Form>
    </>}</Data>
    <p>Patients sign in through the portal link on the CareOS starting page.</p>
  </section>;
}

function PatientProfile({ scope, intent, open, roles, page }: Props) {
  const id = intent?.slice("profile-".length);
  const profile = useResource<Profile>(scope + `patients/${id}/`);
  const portal = page === "patient-portal";
  return <>
    <button className="action back-button" onClick={() => open(portal ? "patient-portal" : "patients")}>← Patient directory</button>
    <Data state={profile}>{({ patient, timeline, reports }) => <>
      <section className="panel profile-card">
        <div className="section-header">
          <div><h2>{patient.name}</h2><p className="muted">P-{patient.id} · Date of birth {patient.birth_date} · Phone {patient.phone || "—"}</p></div>
          {!portal && <div className="row-actions">
            <button className="action" onClick={() => open("followups", `patient-${patient.id}`)}>Create follow-up</button>
            <button className="action primary" onClick={() => open("appointments", `patient-${patient.id}`)}>Book appointment</button>
          </div>}
        </div>
      </section>
      {roles.includes("admin") && roles.includes("reception") && <PortalAccess scope={scope} id={patient.id} />}
      {!portal && <>
      <section className="panel profile-card"><h2>Released reports</h2>
        {reports.length ? <ul>{reports.map((report) => {
          const url = `/api/v1/${scope}patients/${patient.id}/reports/${report.id}/`;
          return <li key={report.id}>
            <strong>{report.name}</strong> <span className="muted">Released {dateTime.format(new Date(report.released_at))} IST</span>
            <div className="row-actions">
              <a className="action" href={url} download>Download report</a>
              {report.has_report && <a className="action" href={url + "scan/"} download>Download scan image</a>}
            </div>
          </li>;
        })}</ul> : <p role="status">No released reports for this patient.</p>}
      </section>
      <section className="panel"><h2>Patient 360° activity</h2>
        {timeline.length ? <ol className="timeline">{timeline.map((entry) => <li key={entry.id}>
          <strong>{entry.label}</strong><span className="muted">{dateTime.format(new Date(entry.at))} IST</span>
          {entry.detail && <p>{entry.detail}</p>}
        </li>)}</ol> : <p role="status">No activity recorded for this patient.</p>}
      </section>
      </>}
    </>}</Data>
  </>;
}

function PatientDirectory(props: Props) {
  const { scope, revision } = props;
  const portal = props.page === "patient-portal";
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [registration, setRegistration] = useState(props.intent === "register" || Boolean(props.intent?.startsWith("enquiry-")));
  const [result, setResult] = useState<{ key: string; value?: Directory; error?: string }>();
  const key = JSON.stringify([revision, query, page]);
  useEffect(() => {
    let current = true;
    const timer = window.setTimeout(() => {
      post<Directory>(scope + "patient-directory/", { query, page }).then(
        (value) => { if (current) setResult({ key, value }); },
        (error: Error) => { if (current) setResult({ key, error: error.message }); },
      );
    }, query ? 230 : 0);
    return () => { current = false; window.clearTimeout(timer); };
  }, [scope, key, query, page]);
  return <>
    {portal ? <p className="muted">Select a patient to check or set up their portal access.</p> : <header className="section-header">
      <div><h1>Patients</h1><p className="muted">Find and manage patients at this facility.</p></div>
      <button className="action primary" onClick={() => setRegistration(true)}>+ New patient</button>
    </header>}
    <section className="panel directory" aria-label="Patient directory">
      <label className="search directory-search"><Icon name="search" /><span className="sr-only">Search by name, patient ID or phone</span>
        <input type="search" placeholder="Search by name, patient ID or phone" maxLength={150} value={query}
          onChange={(event) => { setQuery(event.target.value); setPage(1); }} /></label>
      <Data state={result?.key === key ? result : {}}>{(data) => data.records.length ? <>
        <div className="clinic-table-wrap" tabIndex={0} role="region" aria-label="Patient directory results"><table className="desk-table patient-table" role="table">
          <thead role="rowgroup"><tr role="row">{["Patient name", "Patient ID", "Phone", "Last visit", "Next appointment"].map((label) => <th key={label} scope="col" role="columnheader">{label}</th>)}</tr></thead>
          <tbody role="rowgroup">{data.records.map((patient) => <tr key={patient.id} role="row">
            <td role="cell"><button className="text-action" onClick={() => props.open(portal ? "patient-portal" : "patients", `profile-${patient.id}`)}>{patient.name}</button></td>
            <td role="cell" data-label="Patient ID">P-{patient.id}</td><td role="cell" data-label="Phone">{patient.phone || "—"}</td>
            <td role="cell" data-label="Last visit">{patient.last_visit ? day.format(new Date(patient.last_visit)) : "—"}</td>
            <td role="cell" data-label="Next appointment">{patient.next_appointment ? dateTime.format(new Date(patient.next_appointment)) : "—"}</td>
          </tr>)}</tbody>
        </table></div>
        <div className="pagination">
          <span role="status">{data.total} {data.total === 1 ? "patient" : "patients"} · Page {data.page} of {data.pages}</span>
          <div className="row-actions">
            <button className="action" disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>Previous</button>
            <button className="action" disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Next</button>
          </div>
        </div>
      </> : <p className="empty-state" role="status">{query.trim() ? "No patients match your search." : "No patients have been registered at this facility."}</p>}</Data>
    </section>
    {registration && <Registration {...props} close={() => setRegistration(false)} />}
  </>;
}

export function Patients(props: Props) {
  return props.intent?.startsWith("profile-") ? <PatientProfile {...props} /> : <PatientDirectory {...props} />;
}

type Metric = "appointments" | "no_shows" | "waiting" | "occupied" | "available" | "insurance";
const metrics: [Metric, string, IconName, Props["page"], string][] = [
  ["appointments", "Appointments today", "calendar", "appointments", "today"],
  ["waiting", "Waiting in OPD", "people", "queue", "waiting"],
  ["occupied", "Occupied beds", "bed", "inpatient", "occupied"],
  ["available", "Available beds", "bed", "inpatient", "available"],
  ["insurance", "Pending insurance", "file", "insurance", "pending"],
];

export function VisitStatus({ value }: { value: string }) {
  return <span className={`status status-${value}`}>{status[value] ?? value}</span>;
}

export function Shift({ scope, open, roles, revision, refresh }: Props) {
  const summary = useResource<{ counts: Partial<Record<Metric, number>>; worklist: Visit[] | null }>(scope + "shift/", revision);
  const [doctor, setDoctor] = useState("");
  const [department, setDepartment] = useState("");
  const [visitFilter, setVisitFilter] = useState("");
  const [managed, manage] = useState<Visit>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState<number>();
  const reception = roles.includes("reception");
  const doctorDesk = roles.includes("doctor");
  async function changeVisit(visit: Visit, action: "check-in" | "no-show") {
    setError("");
    setMessage("");
    setPending(visit.id);
    try {
      await post(scope + `appointments/${visit.id}/change/`, { action });
      setMessage(action === "check-in" ? `${visit.patient} checked in · V-${visit.id}` : `V-${visit.id} marked as a no-show.`);
      refresh();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Visit update failed.");
    } finally {
      setPending(undefined);
    }
  }
  return <Data state={summary}>{({ counts, worklist }) => <>
    {reception && <section className="shift-shortcuts" aria-label="Front desk shortcuts">
      <button className="action" onClick={() => open("patients", "register")}><Icon name="addPerson" /> New patient</button>
      <button className="action primary" onClick={() => open("appointments", "booking")}><Icon name="calendar" /> Book appointment</button>
      <button className="action" onClick={() => open("appointments", "walk-in")}><Icon name="person" /> Check in walk-in</button>
      <button className="action" onClick={() => open("queue")}><Icon name="people" /> Open OPD queue</button>
    </section>}
    <section className="metrics shift-metrics" aria-label="Facility summary">
      {metrics.map(([key, label, icon, page, intent]) => counts[key] === undefined ? null :
        <button className="metric" key={key} onClick={() => open(page, intent)}>
          <span className="metric-icon"><Icon name={icon} /></span><div><span>{label}</span><strong>{counts[key]}</strong></div>
        </button>)}
      {counts.no_shows !== undefined && <button className="metric" onClick={() => setVisitFilter("no_show")}>
        <span className="metric-icon"><Icon name="calendar" /></span><div><span>No-shows today</span><strong>{counts.no_shows}</strong></div>
      </button>}
    </section>
    {worklist && <section className="panel shift-worklist">
      <div className="section-header">
        <div><h2>Today’s Patients</h2><p className="muted">Today’s appointments and active OPD visits · IST</p></div>
        <div className="row-actions">{!reception && <button className="action" onClick={() => open("queue")}>Open OPD queue</button>}
          <button className="action" onClick={refresh}>Refresh</button></div>
      </div>
      <div className="desk-filters">
        <label>Doctor<select value={doctor} onChange={(event) => setDoctor(event.target.value)}>
          <option value="">All doctors</option>{[...new Set(worklist.map((row) => row.doctor))].sort().map((name) => <option key={name}>{name}</option>)}
        </select></label>
        <label>Department<select value={department} onChange={(event) => setDepartment(event.target.value)}>
          <option value="">All departments</option>{[...new Set(worklist.map((row) => row.department))].sort().map((name) => <option key={name}>{name}</option>)}
        </select></label>
        <label>Visit type or status<select value={visitFilter} onChange={(event) => setVisitFilter(event.target.value)}>
          <option value="">All visits</option><option value="walk_in">Walk-ins</option>
          <option value="waiting">Waiting</option><option value="no_show">No-shows</option>
        </select></label>
      </div>
      {message && <p className="success-message" role="status">{message}</p>}
      {error && <p className="live-error" role="alert">{error}</p>}
      {(() => {
        const rows = worklist.filter((row) => (!doctor || row.doctor === doctor) && (!department || row.department === department) &&
          (!visitFilter || (visitFilter === "walk_in" ? row.walk_in : row.status === visitFilter)));
        return rows.length ? <div className="clinic-table-wrap" tabIndex={0} role="region" aria-label="Today’s Patients results"><table className="desk-table shift-table" role="table">
          <thead role="rowgroup"><tr role="row">{["Patient", "Appointment", "Doctor / Department", "Queue reference", "Status", "Next action"].map((name) => <th key={name} scope="col" role="columnheader">{name}</th>)}</tr></thead>
          <tbody role="rowgroup">{rows.map((visit) => <tr key={visit.id} role="row">
            <td role="cell">{reception ? <button className="text-action" onClick={() => open("patients", `profile-${visit.patient_id}`)}>{visit.patient}</button> : <strong>{visit.patient}</strong>}
              <small>P-{visit.patient_id}</small></td>
            <td role="cell" data-label="Appointment"><span>{time.format(new Date(visit.scheduled_at))}</span><small>{visit.walk_in ? "Walk-in" : day.format(new Date(visit.scheduled_at))}</small></td>
            <td role="cell" data-label="Doctor / Department">{visit.doctor}<small>{visit.department}</small></td>
            <td role="cell" data-label="Queue reference">{visit.checked_in_at ? <span className="token">V-{visit.id}</span> : "—"}</td>
            <td role="cell" data-label="Status"><VisitStatus value={visit.status} /></td>
            <td role="cell"><div className="row-actions">
              {reception && visit.status === "booked" && <>
                <button className="action primary" disabled={pending !== undefined} onClick={() => void changeVisit(visit, "check-in")}>{pending === visit.id ? "Checking in…" : "Check in"}</button>
                <button className="action" onClick={() => manage(visit)}>Reschedule</button>
                {new Date(visit.scheduled_at).getTime() <= Date.now() && <button className="action" disabled={pending !== undefined}
                  onClick={() => void changeVisit(visit, "no-show")}>Mark no-show</button>}
              </>}
              {reception && ["complete", "no_show"].includes(visit.status) && <button className="action" onClick={() => open("appointments", `patient-${visit.patient_id}`)}>Book follow-up</button>}
              {doctorDesk && !reception && visit.status === "waiting" && <button className="action" onClick={() => open("doctor", `visit-${visit.id}`)}>Doctor Desk</button>}
            </div></td>
          </tr>)}</tbody>
        </table></div> : <p role="status" className="empty-state">{doctor || department || visitFilter ? "No patients match these filters." : "No appointments or active OPD visits to show."}</p>;
      })()}
    </section>}
    {!worklist && !Object.keys(counts).length && <p role="status">Open a module from the sidebar to get started.</p>}
    {managed && <Drawer title={`Reschedule V-${managed.id}`} close={() => manage(undefined)}>
      <Form label="Save appointment time" submit={async (data) => {
        await post(scope + `appointments/${managed.id}/change/`, { action: "reschedule", scheduled_at: scheduledAt(data) });
        manage(undefined); setMessage("Appointment rescheduled."); refresh(); return "";
      }}><AppointmentDateFields initial={new Date(managed.scheduled_at)} /></Form>
    </Drawer>}
  </>}</Data>;
}
