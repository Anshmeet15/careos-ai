import { patientDisplayName, staffDisplayName } from "./displayNames";
import { OPDAutomation } from "./smartOpd";
import { CareOSLogo } from "./branding";
import { QRCode } from "./qrCode";
import { DoctorDirectory } from "./doctorDirectory";
import { Campaigns, Communications } from "./communications";
import { CareReviewDesk, PatientFeedback, Referrals } from "./engagement";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Patients, Shift, VisitStatus } from "./frontDesk";
import { post, useResource } from "./live";
import { Prescribe } from "./pharmacy";
import { EncounterBilling } from "./finance";
import { WorkflowSettings, WorkflowTasks } from "./automation";
import { Enquiries, type Enquiry } from "./enquiries";
import { HospitalProfileEditor } from "./hospitalProfile";
import { FollowUps } from "./followups";
import { Documents } from "./documents";

export type ClinicPage = "opd-automation" | "our-doctors" | "dashboard" | "patients" | "appointments" | "queue" | "doctor" | "review" | "billing" | "setup" | "audit" | "documents" | "laboratory" | "pharmacy" | "inventory" | "inpatient" | "insurance" | "reports" | "followups" | "enquiries" | "communications" | "campaigns" | "referrals" | "feedback" | "care-review";
export type Visit = { id: number; patient: string; patient_id: number; department: string; doctor: string; scheduled_at: string; status: string; token?: string; walk_in: boolean; checked_in_at: string | null };
export type Patient = { id: number; name: string; birth_date: string; phone?: string };
type Department = { id: number; name: string };
type Doctor = { user_id: number; user__username: string; doctorprofile__display_name?: string | null };
type Note = { text: string; version: number; signed_at: string | null;
  diagnosis: string; follow_up_requested: boolean; follow_up_on: string | null;
  prescriptions: { pk: number; medicine__name: string; quantity: number; instructions: string }[];
  prescription_review: string };

type Item = { description: string; amount: string };
type Bill = { number: string; receipt: string; patient: string; items: Item[]; total: string; issued_at: string };
type Summary = { queue: Visit[] | null };
export type Props = {
  scope: string; page: ClinicPage; intent?: string; roles: string[]; departments: Department[];
  revision: number; refresh: () => void; open: (page: ClinicPage, intent?: string) => void;
  leave: () => boolean; setDirty: (dirty: boolean) => void;
};

export const status: Record<string, string> = {
  booked: "Booked", waiting: "Waiting", consultation: "In Consultation", complete: "Completed", cancelled: "Cancelled", no_show: "No-show",
};
const roles = [
  ["admin", "Administrator"], ["reception", "Reception"], ["doctor", "Doctor"],
  ["clinician_reviewer", "Clinician reviewer"], ["billing", "Billing"], ["lab_tech", "Lab technician"], ["pharmacy", "Pharmacy"], ["inventory", "Inventory"],
  ["inpatient", "Inpatient desk"],
  ["insurance", "Insurance desk"], ["housekeeping", "Housekeeping"], ["biomedical", "Biomedical technician"],
  ["theatre", "Theatre coordinator"], ["consent", "Consent coordinator"], ["transport", "Patient transport"], ["quality", "Quality reviewer"],
  ["international", "International desk"],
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
  timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric",
});
const appointmentTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

export function clinicDate(value: string | Date = new Date()) {
  const parts = appointmentDate.formatToParts(value instanceof Date ? value : new Date(value));
  return ["year", "month", "day"].map((name) => parts.find(({ type }) => type === name)?.value).join("-");
}

export function AppointmentDateFields({ initial = new Date() }: { initial?: Date }) {
  return <div className="appointment-date-fields">
    <label>Date (DD/MM/YYYY, IST)<input name="appointment_date" required inputMode="text"
      placeholder="DD/MM/YYYY" maxLength={10} defaultValue={appointmentDate.format(initial)} /></label>
    <label>Time (HH:MM, IST)<input name="appointment_time" required type="time"
      defaultValue={appointmentTime.format(initial)} /></label>
  </div>;
}

export function scheduledAt(data: FormData) {
  const date = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(data.get("appointment_date")).trim());
  if (!date) throw new Error("Enter the date as DD/MM/YYYY, for example 28/11/2026.");
  const [, dayText, monthText, yearText] = date;
  const [day, month, year] = [Number(dayText), Number(monthText), Number(yearText)];
  const clock = String(data.get("appointment_time"));
  const value = new Date(`${yearText}-${monthText}-${dayText}T${clock}:00+05:30`);
  const utcDate = new Date(Date.UTC(year, month - 1, day));
  if (!Number.isFinite(value.getTime()) || utcDate.getUTCFullYear() !== year ||
      utcDate.getUTCMonth() !== month - 1 || utcDate.getUTCDate() !== day) {
    throw new Error("Enter a valid date and time.");
  }
  return value.toISOString();
}

function Choices({ name, label, options, value, initial, change }: {
  name: string; label: string; options: [string | number, string][]; value?: string; initial?: string; change?: (value: string) => void;
}) {
  return <label>{label}<select name={name} required value={value} defaultValue={initial} onChange={change && ((event) => change(event.target.value))}>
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
  return <div className="clinic-table-wrap"><table className={queue ? undefined : "appointments-table"}>
    <thead><tr>{["Visit", "Patient", "Doctor", "Status", ...(!queue ? ["Scheduled", "Actions"] : [])]
      .map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
    <tbody>{rows.map((visit) => <tr key={visit.id}>
      <td><span className="token">V-{visit.id}</span></td>
      <td><strong>{patientDisplayName(visit.patient)}</strong><small>P-{visit.patient_id}</small></td>
      <td>{visit.doctor}<small>{visit.department}</small></td>
      <td><VisitStatus value={visit.status} /></td>
      {!queue && <><td>{appointmentDate.format(new Date(visit.scheduled_at))} · {appointmentTime.format(new Date(visit.scheduled_at))}</td><td>
        {select && <button type="button" className="action manage-visit" aria-haspopup="dialog"
          onClick={() => select(visit)}>Manage</button>}
      </td></>}
    </tr>)}</tbody>
  </table></div>;
}

function Queue({ scope, intent, revision, refresh, open }: Props) {
  const waiting = intent === "waiting";
  const summary = useResource<Summary>(waiting ? null : scope + "dashboard/", revision);
  const shift = useResource<{ worklist: Visit[] }>(waiting ? scope + "shift/" : null, revision);
  return <section className="panel queue">
    <div className="section-header"><h2>{waiting ? "Waiting in OPD" : "Active queue"}</h2>
      <div className="row-actions">{waiting && <button className="action" onClick={() => open("queue")}>Full queue</button>}
        <button className="action" type="button" onClick={refresh}>Refresh queue</button></div></div>
    {waiting ? <Data state={shift}>{(data) => <VisitTable queue rows={data.worklist.filter((row) => row.status === "waiting")} />}</Data>
      : <Data state={summary}>{(data) => <VisitTable queue rows={data.queue ?? []} />}</Data>}
  </section>;
}

function Setup(props: Props) {
  const { scope, revision, refresh } = props;
  return <><HospitalProfileEditor scope={scope} revision={revision} refresh={refresh} />
    <div className="clinic-columns">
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
    </div><Hours {...props}/><WorkflowSettings {...props} /></>;
}

export function PatientSearch({ scope, chosen }: { scope: string; chosen?: (patient: Patient) => void }) {
  const [records, setRecords] = useState<Patient[]>();
  return <>
    <Form label="Search patients" submit={async (data) => {
      setRecords(await post<Patient[]>(scope + "patient-search/", Object.fromEntries(data))); return "";
    }}><Field name="query" label="Name, patient number or phone" /></Form>
    {records && (!records.length ? <p role="status">No patients found.</p> : <ul className="search-records">
      {records.map((record) => <li key={record.id}><strong>{patientDisplayName(record.name)}</strong> · P-{record.id}
        {chosen && <button className="action" type="button" onClick={() => chosen(record)}>Select patient</button>}</li>)}
    </ul>)}
  </>;
}

function BookingPass({ scope, visit }: { scope: string; visit: number }) {
  const [reference, show] = useState("");
  return <>
    <Form label={reference ? "Replace check-in reference" : "Show check-in QR and reference"} submit={async () => {
      const pass = await post<{ reference: string }>(scope + `appointments/${visit}/check-in-pass/`, { reset: Boolean(reference) });
      show(pass.reference); return "";
    }} />
    {reference && <div>
      <QRCode value={reference} label="Patient check-in QR code" />
      <p>Booking reference <strong>{reference}</strong></p>
    </div>}
  </>;
}

function offsetDay(day: string, offset: number) {
  const value = new Date(`${day}T12:00:00+05:30`);
  value.setUTCDate(value.getUTCDate() + offset);
  return clinicDate(value);
}

function AppointmentDesk({ scope, departments, intent, open, revision, refresh, roles }: Props) {
  const [scheduleRevision, reloadSchedule] = useState(0);
  useEffect(() => {
    if (intent) return;
    const check = () => {
      if (!document.hidden) reloadSchedule(version => version + 1);
    };
    const timer = window.setInterval(check, 15000);
    document.addEventListener("visibilitychange", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [intent]);
  const focused = /^appointment-(\d+)$/.exec(intent ?? "")?.[1];
  const [date, setDate] = useState(clinicDate);
  const [days, setDays] = useState(7);
  const [doctorFilter, setDoctorFilter] = useState("");
  const [bookingDay, setBookingDay] = useState(clinicDate);
  const booking = useRef<HTMLHeadingElement>(null);
  const doctors = useResource<Doctor[]>(scope + "doctors/", revision);
  const visits = useResource<Visit[]>(intent === "today" ? null : scope + "appointments/" +
    (focused ? "?visit="+focused : days ? `?from=${encodeURIComponent(date)}&days=${days}` : ""), revision + scheduleRevision);
  const doctorId = /^doctor-(\d+)$/.exec(intent ?? "")?.[1];
  const patientIntent = /^patient-(\d+)(?:-(enquiry|followup)-(\d+))?$/.exec(intent ?? "");
  const patientId = patientIntent?.[1];
  const enquiryId = (patientIntent?.[2] === "enquiry" ? patientIntent[3] : undefined) ?? /^enquiry-(\d+)$/.exec(intent ?? "")?.[1];
  const followupId = patientIntent?.[2] === "followup" ? patientIntent[3] : undefined;
  const enquiry = useResource<Enquiry>(enquiryId ? scope + `enquiries/${enquiryId}/` : null, revision);
  const walkIn = intent === "walk-in";
  const arrivalTime = useState(() => new Date().toISOString())[0];
  const preselected = useResource<{ patient: Patient }>(patientId ? scope + `patients/${patientId}/` : null);
  const [selectedPatient, choose] = useState<Pick<Patient, "id" | "name">>();
  const patient = selectedPatient ?? preselected.value?.patient;
  const todayRows = useResource<{ worklist: Visit[]; date: string }>(intent === "today" ? scope + "shift/" : null, revision);

  const [selectedVisit, manage] = useState<Visit>();
  const managed = (visits.value ?? todayRows.value?.worklist)?.find((row) => row.id === selectedVisit?.id) ?? selectedVisit;
  const manageDialog = useRef<HTMLDialogElement>(null);
  const manageHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const dialog = manageDialog.current;
    if (dialog && !dialog.open) dialog.showModal();
    manageHeading.current?.focus();
  }, [selectedVisit?.id]);
  const canBook = roles.includes("reception");
  const schedule = focused ? <section className="panel">
    <button className="action" onClick={()=>open("appointments")}>All appointments</button>
    <Data state={visits}>{rows=><VisitTable rows={rows} select={canBook ? manage : undefined}/>}</Data>
  </section> : <section className="panel appointment-schedule">
    <div className="section-header"><div><h2>Appointment schedule</h2><small>Refreshes every 15 seconds</small></div>
      <div className="row-actions" role="group" aria-label="Schedule view">
        {[[1, "Day"], [7, "Week"], [0, "Recent visits"]].map(([value, label]) =>
          <button key={value} type="button" className={value === days ? "action primary" : "action"}
            aria-pressed={days === value} onClick={() => setDays(Number(value))}>{label}</button>)}
      </div>
    </div>
    <div className="desk-filters">
      {days !== 0 && <>
        <label>{days === 7 ? "Week starting (IST)" : "Schedule date (IST)"}<input type="date" value={date}
          min="1900-01-01" max="9998-12-31" onChange={(event) => { if (event.target.value) setDate(event.target.value); }} /></label>
        <div className="row-actions">
          <button className="action" onClick={() => setDate(offsetDay(date, -days))}>Previous</button>
          <button className="action" onClick={() => setDate(clinicDate())}>Today</button>
          <button className="action" onClick={() => setDate(offsetDay(date, days))}>Next</button>
        </div>
      </>}
      <label>Filter by doctor<select value={doctorFilter} onChange={(event) => setDoctorFilter(event.target.value)}>
        <option value="">All doctors</option>
        {doctors.value?.map((doctor) => <option key={doctor.user_id} value={doctor.doctorprofile__display_name || doctor.user__username}>
          {doctor.doctorprofile__display_name || staffDisplayName(doctor.user__username)}
        </option>)}
      </select></label>
    </div>
    <Data state={visits}>{(visits) => {
      const rows = visits.filter((visit) => !doctorFilter || visit.doctor === doctorFilter);
      if (!days) return <VisitTable rows={rows} select={canBook ? manage : undefined} />;
      return <div className="schedule-days">
        {Array.from({ length: days }, (_, index) => {
          const day = offsetDay(date, index);
          const entries = rows.filter((visit) => clinicDate(visit.scheduled_at) === day);
          return <section key={day} className="schedule-day">
            <div className="section-header"><h3><time dateTime={day}>{new Intl.DateTimeFormat("en-IN", {
              weekday: "short", day: "numeric", month: "short", timeZone: "Asia/Kolkata",
            }).format(new Date(`${day}T12:00:00+05:30`))}</time></h3>
              {canBook && <button className="action" aria-label={`Book on ${day}`} onClick={() => {
                setBookingDay(day);
                booking.current?.focus();
              }}>Book on this date</button>}
            </div>
            {entries.length ? <VisitTable rows={entries} select={canBook ? manage : undefined} />
              : <p className="muted">No scheduled visits.</p>}
          </section>;
        })}
      </div>;
    }}</Data>
  </section>;
  return <>
    {canBook && <Hours scope={scope} departments={departments} roles={roles}/>}
    {!intent && schedule}
    <div className="clinic-columns">
      <section className="panel"><h2>Find patient for booking</h2><PatientSearch scope={scope} chosen={choose} /></section>
      <section className="panel"><h2 ref={booking} tabIndex={-1}>{walkIn ? "Check in walk-in" : "Book appointment"}</h2>
        {enquiry.value && <p>Enquiry · {enquiry.value.name}</p>}
        {enquiry.error && <p role="alert" className="live-error">{enquiry.error}</p>}
        <p>{patient ? `${patientDisplayName(patient.name)} · P-${patient.id}` : "Select a patient to book."}</p>
        {preselected.error && <p role="alert" className="live-error">{preselected.error}</p>}
        <Data state={doctors}>{(staff) => <Form label={walkIn ? "Check in walk-in" : "Book appointment"}
          disabled={!patient || !staff.length || !departments.length || Boolean(enquiryId && (!enquiry.value || enquiry.value.completed_at))} submit={async (data) => {
            await post(scope + "appointments/", {
              patient: patient?.id, department: data.get("department"), doctor: data.get("doctor"), scheduled_at: walkIn ? arrivalTime : scheduledAt(data),
              walk_in: walkIn, enquiry: enquiryId, followup: followupId,
            }); refresh(); return walkIn ? "Walk-in checked in." : "Appointment booked.";
          }}>
          <Choices label="Department" name="department" options={departments.map(({ id, name }) => [id, name])} />
          <Choices label="Doctor" name="doctor" initial={doctorId} options={staff.map((doctor) => [doctor.user_id, doctor.doctorprofile__display_name || doctor.user__username])} />
          {!walkIn && <AppointmentDateFields key={bookingDay} initial={new Date(`${bookingDay}T09:00:00+05:30`)} />}
        </Form>}</Data>
      </section>
    </div>
    {intent === "today" ? <section className="panel queue">
      <div className="section-header"><h2>Today’s appointments</h2>
        <button className="action" onClick={() => open("appointments")}>All appointments</button></div>
      <Data state={todayRows}>{(data) => <VisitTable rows={data.worklist.filter(
        (row) => !row.walk_in && row.status !== "cancelled" && clinicDate(row.scheduled_at) === data.date)} select={canBook ? manage : undefined} />}</Data>
    </section> : intent && schedule}
    {managed && <dialog className="appointment-management" ref={manageDialog}
      aria-labelledby="manage-appointment-title" onClose={() => manage(undefined)}>
      <header className="manage-header">
        <div>
          <h2 id="manage-appointment-title" tabIndex={-1} ref={manageHeading}>Manage V-{managed.id}</h2>
          {managed.token && <p>OPD token {managed.token}</p>}
          <p>{patientDisplayName(managed.patient)} · {status[managed.status]}</p>
        </div>
        <button type="button" className="action" onClick={() => manageDialog.current?.close()}>Close</button>
      </header>
      <div className="manage-body">
      <div className="appointment-actions">
        <button className="action primary" type="button" onClick={() => {
          choose({ id: managed.patient_id, name: managed.patient });
          manageDialog.current?.close();
          booking.current?.focus();
        }}>Book follow-up</button>
        {(managed.status === "waiting" || managed.status === "consultation") &&
          <button className="action" type="button" onClick={() => open("queue")}>View OPD Queue</button>}
        {managed.status === "complete" && roles.includes("billing") &&
          <button className="action" type="button" onClick={() => open("billing", `visit-${managed.id}`)}>Open billing</button>}
        {managed.status === "complete" && roles.includes("pharmacy") &&
          <button className="action" type="button" onClick={() => open("pharmacy", String(managed.id))}>Go to Pharmacy</button>}
      </div>
      {(managed.status === "waiting" || managed.status === "consultation") && roles.includes("pharmacy") &&
        <p>Pharmacy is available after clinician sign-off. Refresh Appointments after the visit is signed.</p>}
      {managed.status === "booked" && <BookingPass scope={scope} visit={managed.id} />}
      {managed.status === "booked" && <div className="manage-booked">
        <Form label="Check in" submit={async () => {
          await post(scope + `appointments/${managed.id}/change/`, { action: "check-in" }); refresh(); return "Checked in.";
        }} />
        <Form label="Reschedule" submit={async (data) => {
          await post(scope + `appointments/${managed.id}/change/`, {
            action: "reschedule", scheduled_at: scheduledAt(data),
          }); refresh(); return "Appointment rescheduled.";
        }}><AppointmentDateFields key={managed.scheduled_at} initial={new Date(managed.scheduled_at)} /></Form>
        <Form label="Cancel appointment" submit={async () => {
          if (!window.confirm("Cancel this appointment?")) return "";
          await post(scope + `appointments/${managed.id}/change/`, { action: "cancel" }); refresh(); return "Appointment cancelled.";
        }} />
      </div>}
      </div>
    </dialog>}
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
      {value.diagnosis && <p>Diagnosis · {value.diagnosis}</p>}
      {value.follow_up_requested && <p>Follow-up · {value.follow_up_on || "Default clinic interval"}</p>}
      {!!value.prescriptions.length && <ul aria-label="Prescription for review">
        {value.prescriptions.map(item => <li key={item.pk}>{item.medicine__name} · {item.quantity} · {item.instructions}</li>)}
      </ul>}
      {value.signed_at ? <p role="status">Signed {new Date(value.signed_at).toLocaleString()}</p> :
        <Form label="Sign note" disabled={!value.version} submit={async () => {
          setSaved(await post<Note>(path + "sign/", { version: value.version, prescription_review: value.prescription_review })); refresh(); return "Encounter signed.";
        }} />}
    </>;
    return <Form label="Save draft" submit={async (data) => {
      setSaved(await post<Note>(path + "note/", { text: data.get("text"), version: value.version,
        diagnosis: data.get("diagnosis"), follow_up_requested: data.has("follow_up_requested") || Boolean(data.get("follow_up_on")),
        follow_up_on: data.get("follow_up_on") || null }));
      setDirty(false); refresh(); return "Draft saved.";
    }}>
      <label>Encounter notes<textarea key={value.version} name="text" required maxLength={20000} defaultValue={value.text}
        onChange={(event) => setDirty(event.target.value !== value.text)} /></label>
      <label>Diagnosis (if documented)<input name="diagnosis" maxLength={500} defaultValue={value.diagnosis}
        onChange={() => setDirty(true)} /></label>
      <label className="check-control"><input type="checkbox" name="follow_up_requested" defaultChecked={value.follow_up_requested}
        onChange={() => setDirty(true)} /> Recommend a follow-up using the clinic default interval</label>
      <label>Specific follow-up date (optional)<input type="date" name="follow_up_on" defaultValue={value.follow_up_on ?? ""}
        onChange={() => setDirty(true)} /></label>
    </Form>;
  }}</Data>;
}

function Billing({ scope, visit }: { scope: string; visit: Visit }) {
  const path = scope + `appointments/${visit.id}/bill/`;
  const result = useResource<{ bill: Bill | null; has_invoice: boolean }>(path);
  const [issued, setIssued] = useState<Bill>();
  const [items, setItems] = useState([{ id: 0, description: "", amount: "" }]);
  const [nextId, setNext] = useState(1);
  const cents = items.reduce((sum, item) => {
    const [whole, fraction = ""] = item.amount.split(".");
    return sum + (/^\d*(\.\d{0,2})?$/.test(item.amount) ? Number(whole) * 100 + Number(fraction.padEnd(2, "0")) : 0);
  }, 0);
  return <Data state={result}>{(data) => {
    const bill = issued ?? data.bill;
    if (data.has_invoice) return <p role="status">Open the existing account in Invoices and payments below.</p>;
    if (bill) return <>
      <article className="receipt">
        <CareOSLogo />
        <h2>Bill {bill.number}</h2><p>{patientDisplayName(bill.patient)}</p>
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

function VisitDesk({ scope, revision, page, intent, leave, setDirty, refresh }: Props) {
  const [lookup,findVisit] = useState(/^visit-(\d+)$/.exec(intent ?? "")?.[1] ?? "");
  const visits = useResource<Visit[]>(scope + "appointments/" + (lookup ? "?visit="+lookup : ""), revision);
  const [visitId, setVisit] = useState(/^visit-(\d+)$/.exec(intent ?? "")?.[1] ?? "");
  return <section className="panel">
    <Form label="Find historical visit" submit={async data=>{if(leave()){const id=String(data.get("id"));findVisit(id);setVisit(id)}return ""}}>
      <label>Visit number (leave blank for recent visits)<input type="number" min="1" name="id"/></label>
    </Form>
    {page === "billing" && <button className="action" type="button" onClick={refresh}>Refresh visits</button>}
    <Data state={visits}>{(rows) => {
    const visit = rows.find((entry) => String(entry.id) === visitId);
    if (!rows.length) return <p role="status">No visits available for this role.</p>;
    return <>
      <Choices name="visit" label="Visit" value={visitId} change={(value) => { if (leave()) setVisit(value); }}
        options={rows.map((entry) => [entry.id, `V-${entry.id} · ${patientDisplayName(entry.patient)} · ${status[entry.status]}`])} />
      {visit && page === "billing" && (visit.status === "complete"
        ? <Billing key={visit.id} scope={scope} visit={visit} />
        : <p role="status" className="live-error">{visit.status === "cancelled"
          ? "This visit was cancelled."
          : "Billing is pending. An authorized clinician must sign the encounter note first. Refresh visits after sign-off."}</p>)}
      {visit && page !== "billing" &&
        <Encounter key={`note-${visit.id}`} scope={scope} page={page} visit={visit} refresh={refresh} setDirty={setDirty} />}
      {visit && page === "doctor" && ["consultation", "complete"].includes(visit.status) &&
        <><Publisher key={visit.id} path={scope+"appointments/"+visit.id+"/publish/"}/>{visit.status === "consultation" && <Prescribe key={`rx-${visit.id}`} scope={scope} visit={visit.id} refresh={refresh} />}</>}
    </>;
  }}</Data></section>;
}

export function ClinicFlow(props: Props) {
  switch (props.page) {
    case "opd-automation": return <OPDAutomation {...props} />;
    case "our-doctors": return <DoctorDirectory {...props} />;
    case "dashboard": return <Shift {...props} />;
    case "queue": return <Queue {...props} />;
    case "setup": return <Setup {...props} />;
    case "patients": return <>{props.roles.includes("admin") && !props.intent && <ArchiveQueue scope={props.scope}/>}<Patients {...props} /></>;
    case "followups": return <FollowUps {...props} />;
    case "enquiries": return <><Enquiries {...props} /><WorkflowTasks {...props} /></>;
    case "communications": return <Communications {...props} />;
    case "campaigns": return <Campaigns {...props} />;
    case "referrals": return <Referrals {...props} />;
    case "feedback": return <PatientFeedback {...props} />;
    case "care-review": return <CareReviewDesk {...props} />;
    case "appointments": return <AppointmentDesk {...props} />;
    case "doctor":
    case "review": return <VisitDesk {...props} />;
    case "billing": return <><VisitDesk {...props} /><EncounterBilling {...props} /></>;
    case "documents": return <Documents scope={props.scope} roles={props.roles} />;
    default: return null;
  }
}

import { ArchiveQueue, Publisher, Hours } from "./chartStaff";
