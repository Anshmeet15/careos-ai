import { patientDisplayName } from "./displayNames";
import { useEffect, useState } from "react";
import { auth, post, useResource, type Session } from "./live";
import { Form, status } from "./workflow";
import { days, type Doctor, type Entry } from "./chartStaff";
import { HospitalLanding } from "./hospitalLanding";
import { AccessDialog } from "./accessDialog";
import { MyLiveToken } from "./smartOpd";
import { CareOSMark } from "./branding";
import { Icon, type IconName } from "./icons";
import "./patientChart.css";

type Visit = {
  id: number;
  at: string;
  doctor: number;
  name: string;
  unit: string;
  status: string;
  affected: boolean;
  changed?: string;
  checked?: string;
};
type Stay = {
  visit: number;
  admitted: string;
  discharged?: string;
  ward: string;
  room: string;
  bed: string;
  history: { at: string; ward: string; room: string; bed: string }[];
};
type Report = {
  id: number;
  visit: number;
  at: string;
  type: string;
  result: string;
  file: boolean;
  title: string;
  doctor: string;
};
type Chart = {
  requests: {
    id: number;
    doctor: number | null;
    message: string;
    created: string;
    closed: string | null;
    booked: boolean;
    preferred?: string;
  }[];
  can_request: boolean;
  patient: string;
  id: number;
  branch: string;
  phone: string;
  reminders: boolean;
  whatsapp: boolean;
  prescriptions: { visit_id: number; released_at: string }[];
  followup_reminders: { id: number; visit_id: number; due_date: string }[];
  correction: boolean;
  asof: string;
  support: Record<string, string>;
  doctors: Doctor[];
  visits: Visit[];
  stays: Stay[];
  reports: Report[];
  entries: Entry[];
  medicines: {
    visit_id: number;
    medicine__name: string;
    quantity: number;
    instructions: string;
  }[];
  queue: { id: number; department: string; status: string; ahead: number }[];
  bills: {
    number: string;
    issued_at: string;
    visit: number;
    receipt?: string;
    total: string;
    balance?: string;
    items: { description: string; amount: string }[];
    transactions?: { receipt: string; amount: string; kind: string }[];
  }[];
};
const sections = [
  "Dashboard",
  "My Hospital Stay",
  "Prescriptions",
  "My Appointments",
  "Medical History",
  "Consultations",
  "Surgeries & Procedures",
  "Medical Reports",
  "Bills",
  "My Care Team",
  "Profile & Support",
  "Notifications",
  "Book Appointment",
  "Lab Tests",
  "Live Queue Status",
];
const icons: IconName[] = [
  "home",
  "bed",
  "pill",
  "calendar",
  "file",
  "doctor",
  "doctor",
  "file",
  "billing",
  "people",
  "person",
  "bell",
  "calendar",
  "lab",
  "people",
];
const order = [0, 12, 3, 14, 7, 13, 2, 4, 11, 1, 5, 6, 8, 9, 10];
const day = (t: string) =>
  new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata" }).format(
    new Date(t),
  );
const when = (t: string) =>
  new Date(t).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  }) + " IST";
const empty = <p role="status">No released records here yet.</p>;
const files = "/api/v1/chart/files/";
const invitation =
  location.search.includes("access=existing") &&
  location.hash.startsWith("#activate=")
    ? location.hash.slice(10)
    : "";
if (invitation)
  history.replaceState(null, "", location.pathname + location.search);

export function PatientChart() {
  const session = useResource<Session>("auth/session/");
  const logged = session.value?.patientPortal && !invitation;
  const [revision, update] = useState(0);
  const chart = useResource<Chart>(logged ? "chart/" : null, revision);
  const refresh = () => update((n) => n + 1);
  const [error, fail] = useState("");
  useEffect(() => {
    const check = () => {
      if (!document.hidden) refresh();
    };
    const timer = setInterval(check, 60000);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, []);
  if (session.value && !logged)
    return (
      <>
        <HospitalLanding />
        <AccessDialog
          initial="patient"
          name="CareOS"
          invitation={invitation}
          close={() => location.replace("/")}
          complete={() => location.reload()}
        />
      </>
    );
  return (
    <div className="pc">
      {(error || session.error || chart.error) && (
        <article role="alert">
          {error || session.error || chart.error}{" "}
          <button onClick={() => location.reload()}>Retry</button>
        </article>
      )}
      {chart.value ? (
        <Dashboard
          signOut={async () => {
            try {
              await auth("logout");
              location.replace("/");
            } catch {
              fail("Sign out failed. Retry.");
            }
          }}
          key={chart.value.id}
          c={chart.value}
          refresh={refresh}
        />
      ) : (
        !chart.error &&
        !session.error && <p role="status">Loading your workspace…</p>
      )}
    </div>
  );
}

function bookingKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
function Dashboard({
  c,
  refresh,
  signOut,
}: {
  c: Chart;
  refresh: () => void;
  signOut: () => void;
}) {
  const [collapsed, collapse] = useState(false),
    [mobile, showMenu] = useState(false),
    [account, showProfile] = useState(false);
  const [page, go] = useState(() => location.hash === "#book" ? 12 : 0),
    [q, search] = useState(""),
    [from, start] = useState(""),
    [to, end] = useState("");
  const [episode, filter] = useState(""),
    [unit, specialty] = useState(""),
    [med, tab] = useState("Inpatient");
  const [booking, book] = useState<{
    doctor: number;
    visit?: number;
    origin?: number;
  }>();
  const [date, pick] = useState(""),
    [slot, review] = useState(""),
    [key, retry] = useState("");
  const [cancel, ask] = useState(0);
  const directory = (id: number) => c.doctors.find((d) => d.id === id);
  const visit = (id: number) => c.visits.find((v) => v.id === id)!;
  const name = (v: Visit) => directory(v.doctor)?.name || v.name;
  const entries = (kind: string) => c.entries.filter((e) => e.kind === kind);
  const current = c.stays.find((s) => !s.discharged);
  const upcoming = c.visits
    .filter((v) => v.status === "booked" && Date.parse(v.at) > Date.now())
    .reverse();
  const next = upcoming[0];
  const team = entries("Team").filter((e) => e.status !== "Former");
  const follow = entries("Follow-up").filter((e) => e.status !== "Completed");
  const assigned = new Set([
    ...team.map((e) => e.clinician),
    ...follow.map((e) => visit(e.visit)?.doctor),
    ...c.visits
      .filter((v) => v.status === "consultation" || v.id === current?.visit)
      .map((v) => v.doctor),
  ]);
  const inRange = (d: string) => (!from || d >= from) && (!to || d <= to);
  function navigate(i: number) {
    go(i);
    showMenu(false);
    showProfile(false);
    book(undefined);
    search("");
    start("");
    end("");
    filter("");
    specialty("");
    ask(0);
    window.scrollTo(0, 0);
  }
  function choose(doctor: number, origin?: number, id?: number) {
    navigate(3);
    book({ doctor, origin, visit: id });
    pick("");
    review("");
    retry(bookingKey());
  }
  const selected = directory(booking?.doctor || 0);
  const dates = [...new Set(selected?.slots.map(day))];
  const support = (
    <>
      {c.support.reception_phone && (
        <p>Reception · {c.support.reception_phone}</p>
      )}
      {c.support.emergency_phone && (
        <p>Urgent care · {c.support.emergency_phone}</p>
      )}
      <p>
        {c.support.address} {c.support.opd_hours}
      </p>
    </>
  );
  function entry(e: Entry) {
    return (
      <section key={e.id}>
        <small>
          {e.kind} · {e.day} · {e.status}
        </small>
        <h3>
          {e.title} {e.clinician && directory(e.clinician)?.name}
        </h3>
        {Object.entries(e.regimen).map(([field, value]) => (
          <p key={field}>
            {field} · {value}
          </p>
        ))}
        <p>{e.instructions}</p>
        <small>
          Visit #{e.visit} · {visit(e.visit)?.unit} · {name(visit(e.visit))} ·
          Updated {when(e.updated)}
        </small>
        {e.file && (
          <a href={files + "archive/" + e.id + "/"}>Download original PDF</a>
        )}
        {e.kind === "Follow-up" && e.status !== "Completed" && (
          <button onClick={() => choose(visit(e.visit).doctor, e.visit)}>
            Book follow-up
          </button>
        )}
      </section>
    );
  }
  function report(r: Report) {
    return (
      <section key={r.id}>
        <small>
          {r.type} · Visit #{r.visit} · {when(r.at)}
        </small>
        <h3>{r.title}</h3>
        {r.doctor && <p>Ordered by {r.doctor}</p>}
        <p>{r.result}</p>
        <a href={files + "summary/" + r.id + "/"}>Download result</a>{" "}
        {r.file && (
          <a href={files + "report/" + r.id + "/"}>Download original</a>
        )}
      </section>
    );
  }
  function stay(s: Stay) {
    return (
      <article key={s.visit} className={s.discharged ? "" : "pc-feature"}>
        <small>
          {s.discharged
            ? "Discharged " + when(s.discharged)
            : "CURRENT STAY · ADMITTED"}
        </small>
        <h2>
          {s.ward} · Bed {s.bed}
        </h2>
        <p>
          {c.branch} · Room {s.room || "unavailable"}
        </p>
        <p>Admitted {when(s.admitted)}</p>
        <p>Visit consultant · {name(visit(s.visit))}</p>
        {team.filter((e) => e.visit === s.visit).map(entry)}
        <details>
          <summary>Stay details and transfers</summary>
          {s.history.map((h) => (
            <p key={h.at}>
              {when(h.at)} · {h.ward} · {h.room} · {h.bed}
            </p>
          ))}
          {records(s.visit)}
        </details>
      </article>
    );
  }
  function rx(m: Chart["medicines"][number]) {
    return (
      <section key={m.visit_id + m.medicine__name}>
        <small>{when(visit(m.visit_id).at)} · Signed prescription</small>
        <h3>
          {m.medicine__name} · Quantity {m.quantity}
        </h3>
        <p>{m.instructions}</p>
      </section>
    );
  }
  function records(id: number) {
    const rows = [
      ...c.entries.filter((e) => e.visit === id).map(entry),
      ...c.reports.filter((r) => r.visit === id).map(report),
      ...c.medicines.filter((m) => m.visit_id === id).map(rx),
    ];
    return rows.length ? rows : empty;
  }
  function appointment(v: Visit, manage = false) {
    const d = directory(v.doctor);
    const change = v.status === "booked" && Date.parse(v.at) > Date.now();
    return (
      <article key={v.id}>
        <small>
          {v.status === "booked" ? "Confirmed" : status[v.status]} · Visit #
          {v.id}
        </small>
        {v.affected && (
          <p role="status">
            OPD hours changed. Your booking is held. Contact reception to
            review.
          </p>
        )}
        <h3>{when(v.at)}</h3>
        <p>
          {name(v)} · {d?.specialty || v.unit}
        </p>
        <p>
          {c.branch} {d?.location}
        </p>
        {change && manage && (
          <>
            <button onClick={() => choose(v.doctor, undefined, v.id)}>
              Reschedule
            </button>
            {cancel === v.id ? (
              <Form
                label="Confirm cancellation"
                submit={async () => {
                  await post("chart/booking/", {
                    action: "cancel",
                    visit: v.id,
                    key,
                  });
                  ask(0);
                  refresh();
                  return "Cancelled.";
                }}
              >
                <button type="button" onClick={() => ask(0)}>
                  Keep appointment
                </button>
              </Form>
            ) : (
              <button
                onClick={() => {
                  ask(v.id);
                  retry(bookingKey());
                }}
              >
                Cancel
              </button>
            )}
          </>
        )}
        <details>
          <summary>Encounter details</summary>
          {records(v.id)}
        </details>
      </article>
    );
  }
  function callback(doctor?: number) {
    if (!c.can_request) return null;
    return (
      <Form
        label={doctor ? "Request a time from reception" : "Send to reception"}
        submit={async (data) => {
          await post("chart/callback/", {
            doctor,
            message: data.get("message"),
          });
          refresh();
          return (
            "Requested. See status under " +
            (doctor ? "Appointments" : "Profile & Support") +
            "."
          );
        }}
        reset
      >
        <label>
          {doctor
            ? "Preferred time (IST) · subject to confirmation"
            : "Non-urgent administrative question"}
          <input name="message" maxLength={600} required />
        </label>
        <small>
          Do not include clinical information. Reception handles one open
          request per topic.
        </small>
      </Form>
    );
  }
  function inbox(appointments: boolean, pending = false) {
    return c.requests
      .filter(
        (r) => Boolean(r.doctor) === appointments && (!pending || !r.closed),
      )
      .map((r) => (
        <section key={r.id}>
          <small>
            {r.doctor ? directory(r.doctor)?.name : "Reception"} ·{" "}
            {when(r.created)}
          </small>
          <h3>
            {r.booked
              ? "Converted to appointment"
              : r.closed
                ? "Closed · " + when(r.closed)
                : r.doctor
                  ? "Requested · awaiting confirmation"
                  : "Awaiting reception review"}
          </h3>
          {r.preferred && <p>Requested time · {when(r.preferred)}</p>}
          <p>{r.message}</p>
        </section>
      ));
  }
  function doctor(d: Doctor) {
    return (
      <article key={d.id}>
        <h3>{d.name}</h3>
        <p>
          {[d.specialty, d.unit, c.branch, d.location]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {d.weekly.map(
          (h, i) =>
            h && (
              <p key={i}>
                {days[i]} · {h} IST
              </p>
            ),
        )}
        {d.slots.length ? (
          <>
            <p>Earliest opening · {when(d.slots[0])}</p>
            <button onClick={() => choose(d.id)}>Choose time</button>
          </>
        ) : (
          <>
            <p>No online opening. Contact reception.</p>
            {callback(d.id)}
          </>
        )}
      </article>
    );
  }
  const calendar = (
    <div className="pc-fields">
      <label>
        From
        <input
          type="date"
          value={from}
          onChange={(e) => start(e.target.value)}
        />
      </label>
      <label>
        To
        <input type="date" value={to} onChange={(e) => end(e.target.value)} />
      </label>
    </div>
  );
  const matches = (text: string) =>
    text.toLowerCase().includes(q.toLowerCase());
  const timeline = c.visits.filter(
    (v) =>
      inRange(day(v.at)) &&
      (page !== 5 || ["consultation", "complete"].includes(v.status)) &&
      (!unit || v.unit === unit) &&
      (!episode ||
        (episode === "Admission") === c.stays.some((s) => s.visit === v.id)) &&
      matches(
        [
          v.unit,
          c.branch,
          name(v),
          directory(v.doctor)?.specialty,
          ...c.entries
            .filter((e) => e.visit === v.id)
            .map((e) => e.title + " " + e.instructions),
        ].join(" "),
      ),
  );
  const reports = c.reports.filter((r) => inRange(day(r.at)));
  const archives = entries("Archive").filter((e) => inRange(e.day));
  const searchBox = (
    <label>
      Search
      <input
        value={q}
        placeholder="Doctor, specialty or branch"
        onChange={(e) => search(e.target.value)}
      />
    </label>
  );
  return (
    <div
      className={
        "pc-shell" + (collapsed ? " compact" : "") + (mobile ? " expanded" : "")
      }
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          showProfile(false);
          showMenu(false);
        }
      }}
    >
      <header>
        <button
          className="menu-toggle"
          aria-label="Toggle navigation"
          aria-controls="patient-menu"
          aria-expanded={mobile}
          onClick={() => {
            showMenu(!mobile);
            showProfile(false);
          }}
        >
          <Icon name="menu" />
        </button>
        <a href="/">
          <CareOSMark />
          CareOS <b>Patient Portal</b>
        </a>
        <button
          className="pc-bell"
          aria-label="Notifications"
          onClick={() => navigate(11)}
        >
          <Icon name="bell" />
        </button>
        <div
          className="account-menu"
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) showProfile(false);
          }}
        >
          <button
            aria-label="Patient menu"
            aria-expanded={account}
            onClick={() => showProfile(!account)}
          >
            <b>{c.patient.slice(0, 1)}</b>
            <span>{patientDisplayName(c.patient)}</span>
            <Icon name="chevron" />
          </button>
          {account && (
            <div>
              <button onClick={() => navigate(10)}>Profile & Support</button>
              <button onClick={signOut}>Sign out</button>
            </div>
          )}
        </div>
      </header>
      <div className="pc-layout">
        <nav id="patient-menu" aria-label="Patient sections">
          <button
            className="collapse-toggle"
            aria-label="Collapse sidebar"
            aria-expanded={!collapsed}
            onClick={() => collapse(!collapsed)}
          >
            <Icon name="menu" />
            <span>My workspace</span>
          </button>
          {order.map((i) => (
            <button
              key={i}
              title={sections[i]}
              aria-label={sections[i]}
              aria-current={page === i ? "page" : undefined}
              onClick={() => navigate(i)}
            >
              <Icon name={icons[i]} />
              <span>{sections[i]}</span>
            </button>
          ))}
          <button
            className="sign-out"
            title="Sign out"
            aria-label="Sign out"
            onClick={signOut}
          >
            <Icon name="person" />
            <span>Sign out</span>
          </button>
        </nav>
        <main>
          <div className="pc-intro">
            <div>
              <small>
                {c.branch} · P-{c.id}
              </small>
              <h1>{page === 0 ? "Hello, " + c.patient : sections[page]}</h1>
            </div>
            <div className="pc-tools">
              <small>Updated {when(c.asof)}</small>
              <button onClick={refresh}>Refresh</button>
            </div>
          </div>
          {page === 13 && (
            <>
              <article>
                <h2>Lab tests and collection</h2>
                <p>
                  Open the hospital lab catalogue to request a test or check
                  your collection requests.
                </p>
                <a href="/#portal-service-lab-tests">Browse lab tests →</a>
              </article>
              <h2>Released lab results</h2>
              {c.reports.filter((r) => r.type === "Laboratory").map(report)}
              <button onClick={() => navigate(7)}>All medical reports</button>
            </>
          )}
          {page === 11 && (
            <>
              <article>
                <h2>Appointment updates</h2>
                {upcoming.length === 0 &&
                  !c.visits.some((v) => v.status === "cancelled") && (
                    <p>No appointment updates.</p>
                  )}
                {upcoming.map((v) => (
                  <p key={v.id}>
                    {v.affected
                      ? "Schedule changed · contact reception"
                      : v.changed
                        ? "Rescheduled"
                        : "Confirmed"}{" "}
                    · {name(v)} · {when(v.at)}
                  </p>
                ))}
                {c.visits
                  .filter((v) => v.status === "cancelled")
                  .map((v) => (
                    <p key={v.id}>Cancelled · {when(v.at)}</p>
                  ))}
                <button onClick={() => navigate(3)}>Manage appointments</button>
              </article>
              <h2>Report releases</h2>
              {!c.reports.length && !archives.length && empty}
              {c.reports.map((r) => (
                <article key={r.id}>
                  {r.title} · {when(r.at)}{" "}
                  <button onClick={() => navigate(7)}>View results</button>
                </article>
              ))}
              {archives.map(entry)}
              <h2>Follow-ups</h2>
              {follow.length ? follow.map(entry) : empty}
              {inbox(true)}
              {inbox(false)}
            </>
          )}
          {page === 0 && (
            <>
              {current && stay(current)}
              <MyLiveToken />
              <div className="pc-overview">
                <section className="next-visit">
                  <Icon name="calendar" />
                  <h2>Next appointment</h2>
                  {next ? (
                    appointment(next)
                  ) : (
                    <p>No upcoming confirmed visit.</p>
                  )}
                  <button onClick={() => navigate(next ? 3 : 12)}>
                    {next ? "Manage appointment" : "Book an appointment"}
                  </button>
                </section>
                <div className="pc-quick">
                  {[7, 2, 4, 11].map((i) => (
                    <button key={i} onClick={() => navigate(i)}>
                      <Icon name={icons[i]} />
                      {sections[i]}
                    </button>
                  ))}
                </div>
              </div>
              {inbox(true, true)}
              {c.reminders && (
                <div className="pc-reminders">
                  {upcoming.slice(0, 2).map((v) => (
                    <p key={v.id}>
                      {v.changed ? "Rescheduled" : "Upcoming"} · {name(v)} ·{" "}
                      {when(v.at)}
                    </p>
                  ))}
                  {c.reports.slice(0, 1).map((r) => (
                    <p key={r.id}>
                      Report released · {r.title} · {when(r.at)}
                    </p>
                  ))}
                </div>
              )}
              <h2>Follow-up reminders</h2>
              {c.followup_reminders.map(row => (
                <article key={row.id}>
                  <strong>Recommended by {row.due_date}</strong>{" "}
                  <button onClick={() => choose(visit(row.visit_id).doctor, row.visit_id)}>Request follow-up appointment</button>
                </article>
              ))}
              {follow.length ? (
                follow.map(entry)
              ) : (
                !c.followup_reminders.length && <p>No published follow-ups due.</p>
              )}
              <h2>Latest records</h2>
              {(c.reports.length > 0 || archives.length > 0) && (
                <button onClick={() => navigate(7)}>View latest report</button>
              )}
              {!c.entries.some((e) => e.kind !== "Follow-up") &&
                !c.reports.length && <p>No other released records yet.</p>}
              {c.entries
                .filter((e) => e.kind !== "Follow-up")
                .slice()
                .sort((a, b) => b.updated.localeCompare(a.updated))
                .slice(0, 3)
                .map(entry)}
              {!current && c.stays.length > 0 && (
                <button onClick={() => navigate(1)}>
                  Previous hospital stays
                </button>
              )}
              <h2>My care team</h2>
              {c.doctors.filter((d) => assigned.has(d.id)).map(doctor)}
              {!assigned.size && <p>No current treating doctor recorded.</p>}
              <button onClick={() => navigate(9)}>Find a doctor</button>
            </>
          )}
          {page === 1 &&
            (c.stays.length ? (
              c.stays
                .slice()
                .sort((a, b) => b.admitted.localeCompare(a.admitted))
                .map(stay)
            ) : (
              <p>No hospital stays recorded.</p>
            ))}
          {page === 2 && (
            <>
              <p>
                These are orders or prescriptions. Administration times are
                unavailable.
              </p>
              {["Inpatient", "Discharge medicine", "Outpatient"].map((k) => (
                <button aria-pressed={k === med} key={k} onClick={() => tab(k)}>
                  {k}
                </button>
              ))}
              {med === "Outpatient" && c.prescriptions.length > 0 && <ul>
                {c.prescriptions.map(rx => <li key={rx.visit_id}>
                  <a href={`/api/v1/chart/prescriptions/${rx.visit_id}/pdf/`}>Download signed prescription · {when(rx.released_at)}</a>
                </li>)}
              </ul>}
              {med === "Outpatient"
                ? c.medicines.length
                  ? c.medicines.map(rx)
                  : empty
                : entries(med).length
                  ? entries(med).map(entry)
                  : empty}
            </>
          )}
          {page === 3 && (
            <>
              {booking ? (
                <article>
                  <button onClick={() => navigate(9)}>
                    Choose another doctor
                  </button>
                  <h2>
                    {booking.visit ? "Reschedule" : "Request an appointment"} · {selected?.name}
                  </h2>
                  <p>
                    {c.branch} · {selected?.unit} · {selected?.location}
                  </p>
                  {dates.length ? (
                    <>
                      <label>
                        Available dates
                        <select
                          value={date}
                          onChange={(e) => {
                            pick(e.target.value);
                            review("");
                          }}
                        >
                          <option value="">Choose a date</option>
                          {dates.map((d) => (
                            <option key={d}>{d}</option>
                          ))}
                        </select>
                      </label>
                      {selected?.slots
                        .filter((t) => day(t) === date)
                        .map((t) => (
                          <button
                            key={t}
                            aria-pressed={slot === t}
                            onClick={() => review(t)}
                          >
                            {when(t)}
                          </button>
                        ))}
                      {slot && !selected?.slots.includes(slot) && (
                        <p role="alert">
                          This slot is no longer available. Choose a different
                          time.
                        </p>
                      )}
                      {slot && selected?.slots.includes(slot) && (
                        <Form
                          label={booking.visit ? "Confirm reschedule" : "Send appointment request"}
                          submit={async () => {
                            try {
                              await post(booking.visit ? "chart/booking/" : "chart/appointment-requests/", {
                                ...booking,
                                key,
                                ...(booking.visit ? { action: "reschedule" } : {}),
                                scheduled_at: slot,
                              });
                              book(undefined);
                              return booking.visit ? "Rescheduled." : "Request sent. Reception will confirm your visit.";
                            } finally {
                              refresh();
                            }
                          }}
                        >
                          <h3>
                            Review · {booking.origin ? "Follow-up" : "OPD"} ·{" "}
                            {when(slot)}
                          </h3>
                          <p>
                            {selected.name} · {c.branch} · {selected.location}
                          </p>
                        </Form>
                      )}
                    </>
                  ) : (
                    <>
                      <p>
                        No online opening in the next 30 days. Contact
                        reception.
                      </p>
                      {support}
                      {selected && callback(selected.id)}
                    </>
                  )}
                </article>
              ) : (
                <button onClick={() => navigate(9)}>Select doctor</button>
              )}
              <MyLiveToken />
              {inbox(true)}
              <h2>Upcoming</h2>
              {upcoming.length ? (
                upcoming.map((v) => appointment(v, true))
              ) : (
                <p>No upcoming visits.</p>
              )}
              <h2>History</h2>
              {c.visits
                .filter((v) => !upcoming.includes(v))
                .map((v) => appointment(v))}
            </>
          )}
          {(page === 4 || page === 5) && (
            <>
              {calendar}
              {searchBox}
              <label>
                Episode
                <select
                  value={episode}
                  onChange={(e) => filter(e.target.value)}
                >
                  <option value="">All</option>
                  <option>OPD</option>
                  <option>Admission</option>
                </select>
              </label>
              <label>
                Department
                <select
                  value={unit}
                  onChange={(e) => specialty(e.target.value)}
                >
                  <option value="">All</option>
                  {[...new Set(c.visits.map((v) => v.unit))].map((u) => (
                    <option key={u}>{u}</option>
                  ))}
                </select>
              </label>
              {timeline.length
                ? timeline.map((v) => {
                    const s = c.stays.find((x) => x.visit === v.id);
                    return s && page === 4 ? stay(s) : appointment(v);
                  })
                : empty}
            </>
          )}
          {page === 6 &&
            (entries("Procedure").length
              ? entries("Procedure").map(entry)
              : empty)}
          {page === 7 && (
            <>
              {calendar}
              {[...new Set(reports.map((r) => r.type))].map((type) => (
                <div key={type}>
                  <h2>{type}</h2>
                  {reports.filter((r) => r.type === type).map(report)}
                </div>
              ))}
              {archives.map(entry)}
              {!reports.length && !archives.length && empty}
            </>
          )}
          {page === 8 &&
            (c.bills.length
              ? c.bills.map((b) => (
                  <article key={b.number}>
                    <h3>
                      {b.number} · ₹{b.total}
                    </h3>
                    <p>
                      {when(b.issued_at)} · Visit #{b.visit}
                    </p>
                    {b.items.map((item, i) => (
                      <p key={i}>
                        {item.description} · ₹{item.amount}
                      </p>
                    ))}
                    {b.balance !== undefined && (
                      <p>
                        {Number(b.balance) ? "Balance ₹" + b.balance : "Paid"}
                      </p>
                    )}
                    {b.receipt && <p>Receipt {b.receipt}</p>}
                    {b.transactions?.map((t) => (
                      <p key={t.receipt}>
                        {t.receipt} · {t.kind} · ₹{t.amount}
                      </p>
                    ))}
                  </article>
                ))
              : empty)}
          {(page === 9 || page === 12) && (
            <>
              {page === 9 &&
                (assigned.size ? (
                  c.doctors.filter((d) => assigned.has(d.id)).map(doctor)
                ) : (
                  <p>No treating doctor recorded.</p>
                ))}
              <h2>Doctor directory</h2>
              {searchBox}
              {c.doctors
                .filter((d) =>
                  matches([d.name, d.unit, d.specialty, c.branch].join(" ")),
                )
                .map(doctor)}
              {support}
            </>
          )}
          {page === 14 && <MyLiveToken all />}
          {page === 10 && (
            <article>
              <h2>{patientDisplayName(c.patient)}</h2>
              <p>Phone on record · {c.phone || "Unavailable"}</p>
              {support}
              {callback()}
              {inbox(false)}
              <Form
                label={
                  c.correction
                    ? "Withdraw correction request"
                    : "Request profile correction"
                }
                submit={async () => {
                  await post("chart/", {
                    field: "correction",
                    value: !c.correction,
                  });
                  refresh();
                  return "Updated.";
                }}
              >
                <p>
                  {c.correction ? "Review requested. " : ""}Visit reception to
                  verify changes.
                </p>
              </Form>
              <Form
                label={
                  c.reminders
                    ? "Turn off in-app reminders"
                    : "Enable in-app reminders"
                }
                submit={async () => {
                  await post("chart/", {
                    field: "reminders",
                    value: !c.reminders,
                  });
                  refresh();
                  return "Preference updated.";
                }}
              />
              <Form label={c.whatsapp ? "Turn off WhatsApp alerts" : "Enable WhatsApp alerts"}
                submit={async () => {
                  await post("chart/", {field: "whatsapp", value: !c.whatsapp});
                  refresh();
                  return "WhatsApp preference updated.";
                }} />
            </article>
          )}
        </main>
      </div>
    </div>
  );
}
