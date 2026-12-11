import { SurveyFields } from "./engagement";
import { Bmi, HospitalContacts, Medicines, QueueStatus, type ToolsData } from "./patientTools";
import { Icon } from "./icons";
import { useEffect, useState } from "react";
import { auth, post, useResource, type Session } from "./live";
import { AppointmentDateFields, Data, Form, scheduledAt, status } from "./workflow";

type Option = { id: number; name: string };
type Charges = { description: string; amount: string }[];
type PortalData = ToolsData & {
  patient: string; facility: string; departments: Option[]; doctors: Option[];
  appointments: { id: number; scheduled_at: string; status: string; department__name: string; patientfeedback__id: number | null }[];
  reports: { id: number; name: string; result: string; released_at: string; has_report: boolean; visit_id: number }[];
  bills: { number: string; receipt: string; items: Charges; total: string; visit_id: number }[];
  invoices: { id: number; items: Charges; total: string; visit_id: number; receipts: { id: number; amount: string; kind: string }[] }[];
};

const tools = [
  { id: "appointments", label: "Appointments", description: "Book a visit or review your appointments.", icon: "calendar" },
  { id: "visit-history", label: "Visit history", description: "See completed visits and their records.", icon: "file" },
  { id: "my-reports", label: "Released reports", description: "View and download reports released by your care team.", icon: "file" },
  { id: "my-queue", label: "Queue status", description: "See your place in the outpatient queue.", icon: "people" },
  { id: "my-medicines", label: "My medicines", description: "Check prescriptions from signed visits.", icon: "pill" },
  { id: "bills", label: "Bills and receipts", description: "Review charges and recorded payments.", icon: "billing" },
  { id: "bmi", label: "BMI calculator", description: "Calculate BMI privately on this device.", icon: "bars" },
  { id: "contacts", label: "Hospital contacts", description: "Find reception details and OPD hours.", icon: "person" },
] as const;

function portalTool() {
  return tools.find((tool) => "#" + tool.id === window.location.hash);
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
          {!!reports.length && <a href="#my-reports">View reports</a>}
          {!!medicines.length && <a href="#my-medicines">View medicines</a>}
          {!!(bills.length || invoices.length) && <a href="#bills">View bills and receipts</a>}
        </div>
      </li>;
    })}</ul> : <p>No completed visits yet.</p>}
  </section>;
}

function PortalBody({ data, refresh }: { data: PortalData; refresh: () => void }) {
  const [selected, select] = useState(portalTool);
  useEffect(() => {
    const update = () => {
      select(portalTool());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  const counts = {
    appointments: data.appointments.length, "my-reports": data.reports.length, "my-queue": data.queue.length,
    "visit-history": data.appointments.filter((visit) => visit.status === "complete").length,
    "my-medicines": data.medicines.length, bills: data.bills.length + data.invoices.length,
  };
  if (!selected) return <>
    <section className="portal-hero">
      <div><p>{data.facility}</p><h1>Welcome, {data.patient}</h1>
        <p>Manage your appointments, reports, and receipts in one place.</p>
        <a className="action primary" href="#appointments"><Icon name="calendar" /> Book an appointment</a>
        {" "}<a className="action" href="#visit-history">View visit history</a>
      </div>
    </section>
    <section className="portal-directory" aria-labelledby="portal-tools-title">
      <h2 id="portal-tools-title">Your care tools</h2>
      <div className="portal-card-grid">{tools.map(({ id, label, icon, description }) =>
        <a className="portal-tool-card" href={`#${id}`} key={id}>
          <span className="portal-tool-icon"><Icon name={icon} /></span>
          <strong>{label}</strong>
          <span>{description}</span>
          {id in counts && <small>{counts[id as keyof typeof counts]} records</small>}
        </a>
      )}</div>
    </section>
  </>;

  let content;
  switch (selected.id) {
    case "appointments": content = <Appointments data={data} refresh={refresh} />; break;
    case "visit-history": content = <VisitHistory data={data} />; break;
    case "my-reports": content = <Reports data={data} />; break;
    case "my-queue": content = <QueueStatus queue={data.queue} refresh={refresh} />; break;
    case "my-medicines": content = <Medicines medicines={data.medicines} />; break;
    case "bills": content = <Bills data={data} />; break;
    case "bmi": content = <Bmi />; break;
    case "contacts": content = <HospitalContacts contacts={data.contacts} />; break;
  }
  return <>
    <nav className="portal-nav" aria-label="Patient tools">
      <a href="#portal-overview">Overview</a>
      {tools.map(({ id, label }) => <a key={id} href={`#${id}`}
        aria-current={selected.id === id ? "page" : undefined}>{label}</a>)}
    </nav>
    <header className="portal-section-heading"><span className="portal-tool-icon"><Icon name={selected.icon} /></span>
      <div><h1>{selected.label}</h1><p>{selected.description}</p></div>
    </header>
    {content}
  </>;
}

function Appointments({ data, refresh }: { data: PortalData; refresh: () => void }) {
  return (
    <div className="portal-appointments clinic-columns">
      <section className="panel"><h2>Book an appointment</h2>
        <Form label="Book appointment" disabled={!data.doctors.length || !data.departments.length} submit={async (fields) => {
          await post("patient-portal/", { department: fields.get("department"), doctor: fields.get("doctor"),
            scheduled_at: scheduledAt(fields) });
          refresh(); return "Appointment booked.";
        }}>
          {[["Department", "department", data.departments], ["Doctor", "doctor", data.doctors]].map(([label, name, rows]) =>
            <label key={String(name)}>{String(label)}<select name={String(name)} required>
              <option value="">Select {String(label).toLowerCase()}</option>
              {(rows as Option[]).map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </select></label>)}
          <AppointmentDateFields />
        </Form>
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

function Reports({ data }: { data: PortalData }) {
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

export function PatientPortal() {
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision((value) => value + 1);
  const session = useResource<Session>("auth/session/", revision);
  const portal = useResource<PortalData>(session.value?.patientPortal ? "patient-portal/" : null, revision);
  if (session.value?.patientPortal) return <div className="patient-portal">
    <header className="topbar">
      <a className="portal-brand" href="?patient=1"><Icon name="doctor" /> CareOS <span>Patient Portal</span></a>
      <button className="action" onClick={async () => { await auth("logout"); refresh(); }}>Sign out</button>
    </header>
    <main className="portal-main"><Data state={portal}>{(data) => <PortalBody data={data} refresh={refresh} />}</Data></main>
  </div>;
  return <div className="login-page patient-login">
    <header><a className="brand" href="./">CareOS</a></header>
    <main className="login-main"><section className="panel login-panel"><span className="portal-tool-icon"><Icon name="person" /></span><h1>Patient portal sign-in</h1>
      <p className="muted">Sign in to manage your appointments and access your records.</p>
      <Data state={session}>{() => <Form label="Sign in" submit={async (data) => {
        await auth("login", { ...Object.fromEntries(data), workspace: "patient" }); refresh(); return "";
      }}>
        <label>Username<input name="username" required autoComplete="username" /></label>
        <label>Password<input name="password" type="password" required autoComplete="current-password" /></label>
      </Form>}</Data>
    </section></main>
  </div>;
}
