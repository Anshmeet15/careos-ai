import { useState, type FormEvent, type ReactNode } from "react";
import { Icon, type IconName } from "./icons";
import { post, useResource } from "./live";
import { Documents } from "./documents";

export type ClinicPage = "dashboard" | "patients" | "appointments" | "queue" | "doctor" | "review" | "billing" | "setup" | "audit" | "documents" | "laboratory" | "pharmacy" | "inventory" | "inpatient" | "insurance" | "reports";
type Visit = { id: number; patient: string; patient_id: number; department: string; doctor: string; scheduled_at: string; status: string };
type Patient = { id: number; name: string; birth_date: string };
type Department = { id: number; name: string };
type Doctor = { user_id: number; user__username: string };
type Note = { text: string; version: number; signed_at: string | null };
type Item = { description: string; amount: string };
type Bill = { number: string; receipt: string; patient: string; items: Item[]; total: string; issued_at: string };
type Summary = { appointments: number | null; waiting: number | null; consultation: number | null; signed: number | null; queue: Visit[] | null };
type Props = {
  scope: string; page: ClinicPage; intent?: string; roles: string[]; departments: Department[];
  revision: number; refresh: () => void; open: (page: ClinicPage, intent?: string) => void;
  leave: () => boolean; setDirty: (dirty: boolean) => void;
};

const status: Record<string, string> = {
  booked: "Booked", waiting: "Waiting", consultation: "In Consultation", complete: "Completed", cancelled: "Cancelled",
};
const roles = [
  ["admin", "Administrator"], ["reception", "Reception"], ["doctor", "Doctor"],
  ["clinician_reviewer", "Clinician reviewer"], ["billing", "Billing"], ["lab_tech", "Lab technician"], ["pharmacy", "Pharmacy"], ["inventory", "Inventory"],
  ["inpatient", "Inpatient desk"],
  ["insurance", "Insurance desk"],
];

export function Form({ label, submit, children, disabled, reset }: {
  label: string; submit: (data: FormData) => Promise<string>; children?: ReactNode; disabled?: boolean; reset?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setMessage("");
    setError("");
    try {
      setMessage(await submit(data));
      if (reset) form.reset();
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Request failed."); }
    finally { setBusy(false); }
  }
  return <form className="clinic-form" onSubmit={send}>
    <fieldset disabled={busy}>{children}<button className="action primary" disabled={disabled}>{busy ? "Saving…" : label}</button></fieldset>
    {message && <p role="status">{message}</p>}{error && <p role="alert" className="live-error">{error}</p>}
  </form>;
}

function Field({ name, label, type = "text", required = true }: { name: string; label: string; type?: string; required?: boolean }) {
  return <label>{label}<input name={name} type={type} required={required} /></label>;
}

const appointmentDate = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit", month: "2-digit", year: "numeric",
});
const appointmentTime = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

function AppointmentDateFields({ initial = new Date() }: { initial?: Date }) {
  return <div className="appointment-date-fields">
    <label>Date (DD/MM/YYYY)<input name="appointment_date" required inputMode="text"
      placeholder="DD/MM/YYYY" maxLength={10} defaultValue={appointmentDate.format(initial)} /></label>
    <label>Time (HH:MM)<input name="appointment_time" required type="time"
      defaultValue={appointmentTime.format(initial)} /></label>
  </div>;
}

function scheduledAt(data: FormData) {
  const date = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(data.get("appointment_date")).trim());
  if (!date) throw new Error("Enter the date as DD/MM/YYYY, for example 28/11/2026.");
  const [, dayText, monthText, yearText] = date;
  const [day, month, year] = [Number(dayText), Number(monthText), Number(yearText)];
  const [hour, minute] = String(data.get("appointment_time")).split(":").map(Number);
  const value = new Date(year, month - 1, day, hour, minute);
  if (value.getFullYear() !== year || value.getMonth() !== month - 1 || value.getDate() !== day ||
      value.getHours() !== hour || value.getMinutes() !== minute) {
    throw new Error("Enter a valid date and time.");
  }
  return value.toISOString();
}

function Choices({ name, label, options, value, change }: {
  name: string; label: string; options: [string | number, string][]; value?: string; change?: (value: string) => void;
}) {
  return <label>{label}<select name={name} required value={value} onChange={change && ((event) => change(event.target.value))}>
    <option value="">Select {label.toLowerCase()}</option>
    {options.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
  </select></label>;
}

export function Data<T>({ state, children }: { state: { value?: T; error?: string }; children: (value: T) => ReactNode }) {
  if (state.error) return <p role="alert" className="live-error">{state.error}</p>;
  if (state.value === undefined) return <p role="status">Loading…</p>;
  return children(state.value);
}

function VisitTable({ rows, select, queue = false }: { rows: Visit[]; select?: (visit: Visit) => void; queue?: boolean }) {
  if (!rows.length) return <p role="status">{queue ? "No patients in the active OPD queue." : "No appointments."}</p>;
  return <div className="clinic-table-wrap"><table>
    <thead><tr>{["Visit", "Patient", "Doctor", "Status", ...(!queue ? ["Scheduled", "Actions"] : [])]
      .map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
    <tbody>{rows.map((visit) => <tr key={visit.id}>
      <td><span className="token">V-{visit.id}</span></td>
      <td><strong>{visit.patient}</strong><small>P-{visit.patient_id}</small></td>
      <td>{visit.doctor}<small>{visit.department}</small></td>
      <td><span className={`status ${visit.status === "waiting" ? "waiting" : "consulting"}`}>{status[visit.status]}</span></td>
      {!queue && <><td>{appointmentDate.format(new Date(visit.scheduled_at))} · {appointmentTime.format(new Date(visit.scheduled_at))}</td><td>
        {visit.status === "booked" && <button type="button" className="action" onClick={() => select?.(visit)}>Manage</button>}
      </td></>}
    </tr>)}</tbody>
  </table></div>;
}

function Overview({ scope, page, roles, open, revision, refresh }: Props) {
  const summary = useResource<Summary>(scope + "dashboard/", revision);
  const metrics: [keyof Omit<Summary, "queue">, string, IconName][] = [
    ["appointments", "Appointments today (IST)", "calendar"], ["waiting", "Waiting now", "people"],
    ["consultation", "In consultation", "doctor"], ["signed", "Signed visits · all time", "file"],
  ];
  const actions: [boolean, string, IconName, ClinicPage, string?][] = [
    [roles.includes("reception"), "Register Patient", "addPerson", "patients", "register"],
    [roles.includes("reception"), "Book Appointment", "calendar", "appointments", "booking"],
    [roles.includes("doctor"), "Start Encounter", "doctor", "doctor"],
    [roles.includes("clinician_reviewer"), "Review Notes", "file", "review"],
    [roles.includes("billing"), "Open Billing", "billing", "billing"],
    [roles.includes("pharmacy"), "Open Pharmacy", "pill", "pharmacy"],
    [roles.includes("admin"), "Facility Setup", "box", "setup"],
  ];
  return <Data state={summary}>{(data) => <>
    {page === "dashboard" && <section className="metrics" aria-label="Facility summary">{metrics.map(([key, label, icon]) =>
      data[key] !== null && <div key={key} className="metric"><span className="metric-icon"><Icon name={icon} /></span>
        <div><span>{label}</span><strong>{data[key]}</strong></div></div>)}</section>}
    <div className={page === "dashboard" && data.queue ? "overview" : ""}>
      {data.queue && <section className="panel queue"><h2>OPD Queue</h2><VisitTable queue rows={data.queue} />
        {page === "queue" && <button className="action" type="button" onClick={refresh}>Refresh queue</button>}</section>}
      {page === "dashboard" && <section className="panel quick"><h2>Quick Actions</h2><div className="quick-list">
        {actions.filter(([allowed]) => allowed).map(([, label, icon, target, intent], i) =>
          <button key={label} className={i ? "action" : "action primary"} onClick={() => open(target, intent)}><Icon name={icon} />{label}</button>)}
        {!actions.some(([allowed]) => allowed) && <p>No workflow actions for this role.</p>}
      </div></section>}
    </div>
  </>}</Data>;
}

function Setup({ scope, refresh }: Props) {
  return <div className="clinic-columns">
    <section className="panel"><h2>Departments</h2>
      <Form label="Create department" submit={async (data) => {
        await post(scope + "departments/", Object.fromEntries(data)); refresh(); return "Department saved.";
      }}><Field name="name" label="Department name" /></Form>
    </section>
    <section className="panel"><h2>Staff accounts</h2>
      <Form label="Create staff account" reset submit={async (data) => {
        await post(scope + "staff/", Object.fromEntries(data)); refresh(); return "Staff account created.";
      }}>
        <Field name="username" label="Username" /><Field name="password" label="Initial password" type="password" />
        <Choices name="role" label="Role" options={roles.map(([id, text]) => [id, text])} />
      </Form>
    </section>
  </div>;
}

function PatientSearch({ scope, chosen }: { scope: string; chosen?: (patient: Patient) => void }) {
  const [records, setRecords] = useState<Patient[]>();
  return <>
    <Form label="Search patients" submit={async (data) => {
      setRecords(await post<Patient[]>(scope + "patient-search/", Object.fromEntries(data))); return "";
    }}><Field name="query" label="Name, patient number or phone" /></Form>
    {records && (!records.length ? <p role="status">No patients found.</p> : <ul className="search-records">
      {records.map((record) => <li key={record.id}><strong>{record.name}</strong> · P-{record.id}
        {chosen && <button className="action" type="button" onClick={() => chosen(record)}>Select patient</button>}</li>)}
    </ul>)}
  </>;
}

function Patients({ scope, open, intent }: Props) {
  return <div className="clinic-columns">
    <section className="panel"><h2>Patient search</h2><PatientSearch scope={scope} /></section>
    <section className="panel"><h2>Register patient</h2>
      <Form label="Register patient" submit={async (data) => {
        const patient = await post<Patient>(scope + "patients/", Object.fromEntries(data));
        return `Patient registered · P-${patient.id}`;
      }}>
        <label>Patient name<input name="name" required maxLength={150} autoFocus={intent === "register"} /></label>
        <Field name="birth_date" label="Date of birth" type="date" /><Field name="phone" label="Phone (optional)" type="tel" required={false} />
      </Form>
      <button className="action" type="button" onClick={() => open("appointments", "booking")}>Go to booking</button>
    </section>
  </div>;
}

function AppointmentDesk({ scope, departments, revision, refresh }: Props) {
  const doctors = useResource<Doctor[]>(scope + "doctors/", revision);
  const visits = useResource<Visit[]>(scope + "appointments/", revision);
  const [patient, choose] = useState<Patient>();
  const [managed, manage] = useState<Visit>();
  return <>
    <div className="clinic-columns">
      <section className="panel"><h2>Find patient for booking</h2><PatientSearch scope={scope} chosen={choose} /></section>
      <section className="panel"><h2>Book appointment</h2>
        <p>{patient ? `${patient.name} · P-${patient.id}` : "Select a patient to book."}</p>
        <Data state={doctors}>{(staff) => <Form label="Book appointment"
          disabled={!patient || !staff.length || !departments.length} submit={async (data) => {
            await post(scope + "appointments/", {
              patient: patient?.id, department: data.get("department"), doctor: data.get("doctor"), scheduled_at: scheduledAt(data),
            }); refresh(); return "Appointment booked.";
          }}>
          <Choices label="Department" name="department" options={departments.map(({ id, name }) => [id, name])} />
          <Choices label="Doctor" name="doctor" options={staff.map((doctor) => [doctor.user_id, doctor.user__username])} />
          <AppointmentDateFields />
        </Form>}</Data>
      </section>
    </div>
    <section className="panel queue"><h2>Appointment list</h2><Data state={visits}>{(rows) =>
      <VisitTable rows={rows} select={manage} />}</Data></section>
    {managed && <section className="panel" key={managed.id}><h2>Manage V-{managed.id}</h2>
      <Form label="Check in" submit={async () => {
        await post(scope + `appointments/${managed.id}/change/`, { action: "check-in" }); refresh(); return "Checked in.";
      }} />
      <Form label="Reschedule" submit={async (data) => {
        await post(scope + `appointments/${managed.id}/change/`, {
          action: "reschedule", scheduled_at: scheduledAt(data),
        }); refresh(); return "Appointment rescheduled.";
      }}><AppointmentDateFields initial={new Date(managed.scheduled_at)} /></Form>
      <Form label="Cancel appointment" submit={async () => {
        if (!window.confirm("Cancel this appointment?")) return "";
        await post(scope + `appointments/${managed.id}/change/`, { action: "cancel" }); refresh(); return "Appointment cancelled.";
      }} />
    </section>}
  </>;
}

function Encounter({ scope, visit, page, refresh, setDirty }: {
  scope: string; visit: Visit; page: ClinicPage; refresh: () => void; setDirty: (dirty: boolean) => void;
}) {
  const path = scope + `appointments/${visit.id}/`;
  const note = useResource<Note>(path + "note/");
  const [saved, setSaved] = useState<Note>();
  if (visit.status === "waiting" && page === "doctor") return <Form label="Start encounter" submit={async () => {
    await post(path + "change/", { action: "start" }); refresh(); return "Encounter started.";
  }} />;
  return <Data state={note}>{(record) => {
    const value = saved ?? record;
    if (page === "review" || value.signed_at) return <>
      <pre className="clinical-note">{value.text}</pre>
      {value.signed_at ? <p role="status">Signed {new Date(value.signed_at).toLocaleString()}</p> :
        <Form label="Sign note" disabled={!value.version} submit={async () => {
          setSaved(await post<Note>(path + "sign/", { version: value.version })); refresh(); return "Note signed.";
        }} />}
    </>;
    return <Form label="Save draft" submit={async (data) => {
      setSaved(await post<Note>(path + "note/", { text: data.get("text"), version: value.version }));
      setDirty(false); refresh(); return "Draft saved.";
    }}>
      <label>Encounter notes<textarea key={value.version} name="text" required maxLength={20000} defaultValue={value.text}
        onChange={(event) => setDirty(event.target.value !== value.text)} /></label>
    </Form>;
  }}</Data>;
}

function Billing({ scope, visit }: { scope: string; visit: Visit }) {
  const path = scope + `appointments/${visit.id}/bill/`;
  const result = useResource<{ bill: Bill | null }>(path);
  const [issued, setIssued] = useState<Bill>();
  const [items, setItems] = useState([{ id: 0, description: "", amount: "" }]);
  const [nextId, setNext] = useState(1);
  const cents = items.reduce((sum, item) => {
    const [whole, fraction = ""] = item.amount.split(".");
    return sum + (/^\d*(\.\d{0,2})?$/.test(item.amount) ? Number(whole) * 100 + Number(fraction.padEnd(2, "0")) : 0);
  }, 0);
  return <Data state={result}>{(data) => {
    const bill = issued ?? data.bill;
    if (bill) return <>
      <article className="receipt">
        <h2>Bill {bill.number}</h2><p>{bill.patient}</p>
        <table><thead><tr><th scope="col">Item</th><th scope="col">Amount</th></tr></thead>
          <tbody>{bill.items.map((item, index) => <tr key={index}><td>{item.description}</td><td>{item.amount}</td></tr>)}</tbody>
          <tfoot><tr><th scope="row">Total</th><td>{bill.total}</td></tr></tfoot>
        </table>
        <h2>Cash receipt {bill.receipt}</h2><p>{new Date(bill.issued_at).toLocaleString()} · Paid {bill.total}</p>
      </article>
      <button className="action" type="button" onClick={() => window.print()}>Print receipt</button>
    </>;
    return <Form label="Issue bill and cash receipt" submit={async () => {
      setIssued(await post<Bill>(path, { items: items.map(({ description, amount }) => ({ description, amount })) }));
      return "Receipt issued.";
    }}>
      {items.map((item, index) => <div className="bill-line" key={item.id}>
        <label>Item {index + 1}<input required value={item.description}
          onChange={(event) => setItems(items.map((row) => row.id === item.id ? { ...row, description: event.target.value } : row))} /></label>
        <label>Amount {index + 1}<input required type="number" min=".01" step=".01" max="9999999.99" value={item.amount}
          onChange={(event) => setItems(items.map((row) => row.id === item.id ? { ...row, amount: event.target.value } : row))} /></label>
        {items.length > 1 && <button type="button" className="action" onClick={() => setItems(items.filter((row) => row.id !== item.id))}>Remove item {index + 1}</button>}
      </div>)}
      {items.length < 20 && <button type="button" className="action" onClick={() => {
        setItems([...items, { id: nextId, description: "", amount: "" }]); setNext(nextId + 1);
      }}>Add line item</button>}
      <p>Running total <output>{(cents / 100).toFixed(2)}</output></p>
    </Form>;
  }}</Data>;
}

function VisitDesk({ scope, revision, page, leave, setDirty, refresh }: Props) {
  const visits = useResource<Visit[]>(scope + "appointments/", revision);
  const [visitId, setVisit] = useState("");
  return <section className="panel">
    {page === "billing" && <button className="action" type="button" onClick={refresh}>Refresh visits</button>}
    <Data state={visits}>{(rows) => {
    const visit = rows.find((entry) => String(entry.id) === visitId);
    if (!rows.length) return <p role="status">No visits available for this role.</p>;
    return <>
      <Choices name="visit" label="Visit" value={visitId} change={(value) => { if (leave()) setVisit(value); }}
        options={rows.map((entry) => [entry.id, `V-${entry.id} · ${entry.patient} · ${status[entry.status]}`])} />
      {visit && page === "billing" && (visit.status === "complete"
        ? <Billing key={visit.id} scope={scope} visit={visit} />
        : <p role="status" className="live-error">{visit.status === "cancelled"
          ? "This visit was cancelled."
          : "Billing is pending. An authorized clinician must sign the encounter note first. Refresh visits after sign-off."}</p>)}
      {visit && page !== "billing" &&
        <Encounter key={visit.id} scope={scope} page={page} visit={visit} refresh={refresh} setDirty={setDirty} />}
    </>;
  }}</Data></section>;
}

export function ClinicFlow(props: Props) {
  switch (props.page) {
    case "dashboard":
    case "queue": return <Overview {...props} />;
    case "setup": return <Setup {...props} />;
    case "patients": return <Patients {...props} />;
    case "appointments": return <AppointmentDesk {...props} />;
    case "doctor":
    case "review":
    case "billing": return <VisitDesk {...props} />;
    case "documents": return <Documents scope={props.scope} roles={props.roles} />;
    default: return null;
  }
}
