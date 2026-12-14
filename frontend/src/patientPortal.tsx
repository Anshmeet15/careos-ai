import { SurveyFields } from "./engagement";
import { Bmi, HospitalContacts, Medicines, QueueStatus, type ToolsData } from "./patientTools";
import { Icon } from "./icons";
import { useEffect, useState } from "react";
import { post, useResource } from "./live";
import { AppointmentDateFields, Data, Form, scheduledAt, status } from "./workflow";

type Option = { id: number; name: string };
type Charges = { description: string; amount: string }[];
type PortalData = ToolsData & {
  booking_department: number | null; patient: string; facility: string; departments: Option[]; doctors: Option[];
  appointments: { id: number; scheduled_at: string; status: string; department__name: string; patientfeedback__id: number | null }[];
  reports: { id: number; name: string; result: string; released_at: string; has_report: boolean; visit_id: number }[];
  bills: { number: string; receipt: string; items: Charges; total: string; visit_id: number }[];
  invoices: { id: number; items: Charges; total: string; visit_id: number; receipts: { id: number; amount: string; kind: string }[] }[];
};

const tools = [
  { id: "surgeries", label: "Surgeries", description: "Explore procedures and request a callback.", icon: "doctor" },
  { id: "video-consultation", label: "Instant Video Consultation", description: "Request a video consultation without signing in.", icon: "video" },
  { id: "our-doctors", label: "Our Doctors", description: "Find a doctor by name or specialty.", icon: "doctor" },
  { id: "appointments", label: "Appointments", description: "Book a visit or review your appointments.", icon: "calendar" },
  { id: "visit-history", label: "Visit history", description: "See completed visits and their records.", icon: "file" },
  { id: "lab-tests", label: "Lab Tests", description: "Find tests, request a collection or check your reports.", icon: "lab" },
  { id: "my-reports", label: "Released reports", description: "View and download reports released by your care team.", icon: "file" },
  { id: "my-queue", label: "Queue status", description: "See your place in the outpatient queue.", icon: "people" },
  { id: "my-medicines", label: "My medicines", description: "Check prescriptions from signed visits.", icon: "pill" },
  { id: "bills", label: "Bills and receipts", description: "Review charges and recorded payments.", icon: "billing" },
  { id: "bmi", label: "BMI calculator", description: "Calculate BMI privately on this device.", icon: "bars" },
  { id: "feedback", label: "Patient Feedback", description: "Review a completed visit.", icon: "sparkle" },
  { id: "contacts", label: "Hospital contacts", description: "Find reception details and OPD hours.", icon: "person" },
] as const;

export function serviceHash(id: string) {
  return "#portal-service-" + id;
}

export function serviceFor(hash: string) {
  const target = hash === serviceHash("find-care") ? serviceHash("our-doctors") : hash;
  return tools.find(tool => serviceHash(tool.id) === target);
}

const visitDate = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
});

function VisitHistory({ data }: { data: PortalData }) {
  const visits = data.appointments.filter((visit) => visit.status === "complete");
  return <section className="panel" aria-label="Completed visits">
    {visits.length ? <ul className="portal-record-list">{visits.map((visit) => {
      const reports = data.reports.filter((row) => row.visit_id === visit.id);
      const medicines = data.medicines.filter((row) => row.visit_id === visit.id);
      const bills = data.bills.filter((row) => row.visit_id === visit.id);
      const invoices = data.invoices.filter((row) => row.visit_id === visit.id);
      return <li key={visit.id}>
        <h3>V-{visit.id} · {visit.department__name}</h3>
        <p><time dateTime={visit.scheduled_at}>{visitDate.format(new Date(visit.scheduled_at))} IST</time> · Completed</p>
        <dl>
          <dt>Released reports</dt>
          <dd>{reports.length ? reports.map((row) => row.name).join(", ") : "No reports released for this visit."}</dd>
          <dt>Medicines</dt>
          <dd>{medicines.length ? medicines.map((row) => row.name).join(", ") : "No medicines prescribed for this visit."}</dd>
          <dt>Bills and receipts</dt>
          <dd>{bills.map((row) => <div key={row.receipt}>Receipt {row.receipt} · ₹{row.total}</div>)}
            {invoices.map((row) => <div key={row.id}>Invoice {row.id} · ₹{row.total}</div>)}
            {!bills.length && !invoices.length && "No billing records for this visit."}
          </dd>
        </dl>
        <div className="row-actions">
          {!!reports.length && <a href={serviceHash("my-reports")}>View reports</a>}
          {!!medicines.length && <a href={serviceHash("my-medicines")}>View medicines</a>}
          {!!(bills.length || invoices.length) && <a href={serviceHash("bills")}>View bills and receipts</a>}
        </div>
      </li>;
    })}</ul> : <p>No completed visits yet.</p>}
  </section>;
}

export function PatientService({ hash }: { hash: string }) {
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision(value => value + 1);
  const portal = useResource<PortalData>("patient-portal/", revision);
  const selected = serviceFor(hash);
  if (!selected) return null;
  return <section className="hs-wrap patient-portal website-service" aria-labelledby="service-title">
    <div className="service-title">
      <span className="portal-tool-icon"><Icon name={selected.icon} /></span>
      <div><h2 id="service-title" tabIndex={-1}>{selected.label}</h2><p>{selected.description}</p></div>
      <a href="#portal-services">All services ↓</a>
    </div>
    <Data state={portal}>{data =>
      <ServiceContent selected={selected} hash={hash} data={data} refresh={refresh} />}
    </Data>
  </section>;
}

function ServiceContent({ selected, hash, data, refresh }: {
  selected: typeof tools[number]; hash: string; data: PortalData; refresh: () => void;
}) {
  const [doctor, setDoctor] = useState<number>();
  const [department, setDepartment] = useState<Option>();
  const requested = hash === serviceHash("find-care")
    ? data.departments.find(d => d.id === data.booking_department) : undefined;
  useEffect(() => {
    if (selected.id !== "appointments") {
      setDoctor(undefined);
      setDepartment(undefined);
    }
  }, [selected.id]);
  let content;
  switch (selected.id) {
    case "our-doctors": content = <OurDoctors department={requested} choose={id => {
      setDepartment(requested);
      setDoctor(id);
      window.location.hash = serviceHash("appointments");
    }} />; break;
    case "feedback": content = <Feedback data={data} refresh={refresh} />; break;
    case "appointments": content = <Appointments data={data} refresh={refresh} doctor={doctor} department={department?.id} />; break;
    case "visit-history": content = <VisitHistory data={data} />; break;
    case "my-reports": content = <Reports data={data} />; break;
    case "my-queue": content = <QueueStatus queue={data.queue} refresh={refresh} />; break;
    case "my-medicines": content = <Medicines medicines={data.medicines} />; break;
    case "bills": content = <Bills data={data} />; break;
    case "bmi": content = <Bmi />; break;
    case "contacts": content = <HospitalContacts contacts={data.contacts} />; break;
  }
  return content;
}

function Feedback({ data, refresh }: { data: PortalData; refresh: () => void }) {
  const visits = data.appointments.filter(v => v.status === "complete" && !v.patientfeedback__id);
  return <section className="panel">{visits.length ? visits.map(v => <details key={v.id}>
    <summary>{v.department__name} · {visitDate.format(new Date(v.scheduled_at))} IST</summary>
    <Form label="Send feedback" submit={async fields => {
      await post(`patient-portal/visits/${v.id}/feedback/`, Object.fromEntries(fields));
      refresh(); return "Feedback received.";
    }}><SurveyFields /></Form>
  </details>) : <p>No completed visits awaiting feedback.</p>}</section>;
}

function Appointments({ data, refresh, doctor, department }: {
  data: PortalData; refresh: () => void; doctor?: number; department?: number;
}) {
  const [review, setReview] = useState<{ doctor: string; department: string; scheduled_at: string }>();
  const [confirmed, setConfirmed] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function confirm() {
    if (!review || busy) return;
    setBusy(true);
    try {
      await post("patient-portal/", review);
      setConfirmed("Appointment booked for " + visitDate.format(new Date(review.scheduled_at)) + " IST.");
      setReview(undefined);
      refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Booking failed."); }
    finally { setBusy(false); }
  }
  return (
    <div className="portal-appointments clinic-columns">
      <section className="panel"><h2>Book an appointment</h2>
        {confirmed && <p role="status">{confirmed}</p>}
        <div hidden={!!review}>
          <Form label="Review appointment" disabled={!data.doctors.length || !data.departments.length} submit={async fields => {
            const scheduled_at = scheduledAt(fields);
            if (Date.parse(scheduled_at) <= Date.now()) throw new Error("Select a future time.");
            setConfirmed(""); setError("");
            setReview({ department: String(fields.get("department")), doctor: String(fields.get("doctor")), scheduled_at });
            return "";
          }}>
            {(["department", "doctor"] as const).map(name =>
              <label key={name}>{name === "doctor" ? "Doctor" : "Department"}
                <select name={name} required defaultValue={(name === "doctor" ? doctor : department) ?? ""}>
                  <option value="">Select {name}</option>
                  {data[name === "doctor" ? "doctors" : "departments"].map(row =>
                    <option key={row.id} value={row.id}>{row.name}</option>)}
                </select>
              </label>)}
            <AppointmentDateFields />
            <p>Times are in IST. Availability is checked on confirmation.</p>
          </Form>
        </div>
        {review && <div className="booking-review">
          <h3>Review your visit</h3>
          <p>{data.doctors.find(d => String(d.id) === review.doctor)?.name}</p>
          <p>{data.departments.find(d => String(d.id) === review.department)?.name}</p>
          <p>{visitDate.format(new Date(review.scheduled_at))} IST</p>
          {error && <p className="live-error" role="alert">{error}</p>}
          <div className="row-actions">
            <button className="action" disabled={busy} onClick={()=>setReview(undefined)}>Edit</button>
            <button className="action primary" disabled={busy} onClick={confirm}>{busy ? "Booking…" : "Confirm booking"}</button>
          </div>
        </div>}
      </section>
      <section className="panel"><h2>My appointments</h2>
        {data.appointments.length ? <ul className="portal-record-list">{data.appointments.map((row) => <li key={row.id}>
          {row.department__name} · {new Date(row.scheduled_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} IST · {status[row.status]}
          {row.status === "complete" && !row.patientfeedback__id && <details><summary>Give visit feedback</summary>
            <Form label="Submit feedback" submit={async (data) => {
              await post(`patient-portal/visits/${row.id}/feedback/`, Object.fromEntries(data));
              refresh(); return "Feedback submitted.";
            }}><SurveyFields /></Form>
          </details>}
        </li>)}</ul> : <p>No appointments yet.</p>}
      </section>
    </div>
  );
}

const reportPath = "hospital/report-otp/";
type ReportResponse = { demo_code?: string; expires_in: number; reports?: PortalData["reports"] };

export function LabReports() {
  const info = useResource<{ sample: string }>(reportPath);
  const [phone, setPhone] = useState("");
  const [challenge, setChallenge] = useState<ReportResponse>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const reports = challenge?.reports;
  useEffect(() => {
    if (!reports || !challenge) return;
    const timer = window.setTimeout(() => {
      setChallenge(undefined);
      setPhone("");
      setError("Access expired. Verify your phone again.");
    }, challenge.expires_in * 1000);
    return () => window.clearTimeout(timer);
  }, [reports, challenge]);
  async function verify(code?: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try { setChallenge(await post<ReportResponse>(reportPath, { phone, code })); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  if (reports) return <div>
    <button onClick={() => {
      setChallenge(undefined);
      setPhone("");
      post(reportPath, { close: true }).catch(() => setError("Unable to close access. Please close the browser."));
    }}>Close reports</button>
    <Reports data={{ reports }} />
  </div>;
  return <form onSubmit={e => {
    e.preventDefault();
    verify(challenge ? String(new FormData(e.currentTarget).get("code")) : undefined);
  }}>
    <h3>View reports</h3>
    <label>Registered mobile number<input type="tel" required value={phone} readOnly={!!challenge}
      pattern="[0-9]{10}" maxLength={10} placeholder="10-digit mobile number" onChange={e => setPhone(e.target.value)} /></label>
    {!challenge && info.value?.sample && <button type="button" onClick={() => setPhone(info.value!.sample)}>
      Use demo number · {info.value.sample}</button>}
    {challenge && <>
      {challenge.demo_code ? <p>Local demo OTP <strong>{challenge.demo_code}</strong> · No SMS sent.</p> :
        <p>If this number matches one registered patient, use the OTP sent to it. Otherwise contact reception.</p>}
      <label>Enter OTP<input key={challenge.demo_code} name="code" required inputMode="numeric" pattern="[0-9]{6}"
        maxLength={6} autoComplete="one-time-code" /></label>
    </>}
    {error && <p role="alert">{error}</p>}
    <button disabled={busy} className="lab-primary">{busy ? "Please wait…" : challenge ? "Verify and view reports" : "Get OTP"}</button>
    {challenge && <>
      <button type="button" disabled={busy} onClick={() => verify()}>Resend OTP</button>
      <button type="button" disabled={busy} onClick={() => { setChallenge(undefined); setError(""); }}>Change number</button>
    </>}
  </form>;
}

function Reports({ data }: { data: Pick<PortalData, "reports"> }) {
  return (
    <section className="panel" id="my-reports"><h2>Released reports</h2>
      {data.reports.length ? data.reports.map((row) => <article key={row.id}>
        <h3>{row.name}</h3><pre className="clinical-note">{row.result}</pre>
        <div className="row-actions">
          <a className="action" href={`/api/v1/patient-portal/reports/${row.id}/summary/`} download>Download report</a>
          {row.has_report && <a className="action" href={`/api/v1/patient-portal/reports/${row.id}/`}>Download scan image</a>}
        </div>
      </article>) : <p>No released reports.</p>}
    </section>
  );
}

function Bills({ data }: { data: PortalData }) {
  return (
    <section className="panel portal-bills"><h2>Bills and receipts</h2>
      {data.bills.map((bill) => <article key={bill.number}>
        <h3>{bill.number} · {bill.receipt}</h3><p>Total paid {bill.total}</p>
        <ul>{bill.items.map((item, index) => <li key={index}>{item.description} · {item.amount}</li>)}</ul>
      </article>)}
      {data.invoices.map((invoice) => <article key={invoice.id}>
        <h3>INV-{String(invoice.id).padStart(6, "0")}</h3><p>Invoice total {invoice.total}</p>
        <ul>{invoice.items.map((item, index) => <li key={index}>{item.description} · {item.amount}</li>)}</ul>
        {invoice.receipts.map((entry) => <p key={entry.id}>{entry.kind === "refund" ? "Refund" : "Receipt"} {entry.id} · {entry.amount}</p>)}
      </article>)}
      {!data.bills.length && !data.invoices.length && <p>No bills or receipts yet.</p>}
    </section>
  );
}

export type PatientDoctor = {
  department?:number; next_opening?:string|null;
  id: number; display_name: string; specialty: string; credentials: string; experience_years: number | null;
  subspecialty: string; has_photo: boolean; demo: boolean;
};

export function OurDoctors({ department, choose, guest = false }: {
  department?: Option; choose: (id: number) => void; guest?: boolean;
}) {
  const directory = useResource<PatientDoctor[]>(guest ? "hospital/appointments/" : "patient-portal/doctors/");
  const [query, setQuery] = useState("");
  const [specialty, setSpecialty] = useState<string>();
  const [years, setYears] = useState(0);
  return <Data state={directory}>{doctors => {
    const options = Array.from(new Set(doctors.map(d => d.specialty).filter(Boolean))).sort();
    const matching = options.find(s => s.toLowerCase() === department?.name.toLowerCase());
    const filter = specialty ?? matching ?? "";
    const results = doctors.filter(d => (!filter || d.specialty === filter) && (!years || (d.experience_years ?? 0) >= years)
      && [d.display_name, d.specialty, d.subspecialty].some(field => field.toLowerCase().includes(query.trim().toLowerCase())));
    return <section className="patient-doctors">
      {department && <p>Selected department · {department.name}. {!matching && "No exact specialty match. Showing the facility directory."}</p>}
      <div className="row-actions">
        <label>Search doctors<input type="search" placeholder="Name or specialty" value={query}
          onChange={event => setQuery(event.target.value)} /></label>
        <label>Specialty<select value={filter} onChange={e=>setSpecialty(e.target.value)}>
          <option value="">All specialties</option>{options.map(s=><option key={s}>{s}</option>)}
        </select></label>
        <label>Experience<select value={years} onChange={e=>setYears(Number(e.target.value))}>
          <option value="0">Any experience</option>{[5,10,15,20].map(y=><option key={y} value={y}>{y}+ years</option>)}
        </select></label>
      </div>
      <ul>{results.map(d => <li className="panel" key={d.id}>
        {d.has_photo ? <img loading="lazy" alt="" src={`/api/v1/${guest ? "hospital" : "patient-portal"}/doctors/${d.id}/photo/`}/> :
          <span className="portal-tool-icon"><Icon name="doctor" /></span>}
        <div><strong>{d.display_name}</strong><p>{d.specialty}</p>
          {d.demo && <small>Fictional demo profile</small>}
          <details><summary>View Profile</summary>
            <p>{[d.credentials, d.subspecialty, d.experience_years != null && d.experience_years + " years of experience"].filter(Boolean).join(" · ") || "No additional details."}</p>
          </details>
          <button className="action primary" onClick={()=>choose(d.id)}>Book Appointment</button>
        </div>
      </li>)}</ul>
      {!results.length && <p role="status">{doctors.length ? "No matching doctors." : "Contact reception for the current doctor list."}</p>}
      <a className="action" href={serviceHash("appointments")}>{guest ? "Book without choosing a doctor" : "All appointments"}</a>
    </section>;
  }}</Data>;
}
