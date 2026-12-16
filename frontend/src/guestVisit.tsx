import { useState, type FormEvent } from "react";
import { post, useResource } from "./live";
import { Icon } from "./icons";
import { clinicDate } from "./workflow";
import type { PatientDoctor } from "./patientPortal";

export const appointmentSteps = ["Department & doctor", "Day & time", "Your details"];
const steps = ["Department", "Doctor", "Date", "Time", "Details", "Review"];
export function GuestVisit({
  departments,
  selected,
  doctor,
}: {
  departments: { id: number; name: string }[];
  selected?: number;
  doctor?: number;
}) {
  const doctors = useResource<PatientDoctor[]>("hospital/appointments/");
  const [unit, setUnit] = useState(String(selected || "")),
    [clinician, setClinician] = useState(String(doctor || ""));
  const [date, setDate] = useState(""),
    [time, setTime] = useState(""),
    [name, setName] = useState(""),
    [phone, setPhone] = useState("");
  const [step, move] = useState(0),
    [error, fail] = useState(""),
    [busy, setBusy] = useState(false),
    [receipt, done] = useState<number>();
  const dept = departments.find((d) => String(d.id) === unit);
  const options = doctors.value || [],
    picked = options.find((d) => String(d.id) === clinician);
  const preferred = date + "T" + time + ":00+05:30";
  const values = [
    dept?.name || "Help me choose",
    picked?.display_name || "Any available doctor",
    date,
    time + " IST",
    name + " · " + phone,
  ];
  function jump(i: number) {
    move(i);
    fail("");
  }
  async function next(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    if (step >= 3 && !(Date.parse(preferred) > Date.now())) {
      move(3);
      fail("Choose a future time in India or go back to change the date.");
      return;
    }
    if (step === 4 && !name.trim()) {
      fail("Please enter your name.");
      return;
    }
    if (step < 5) {
      jump(step + 1);
      return;
    }
    setBusy(true);
    fail("");
    try {
      const result = await post<{ id: number }>("hospital/appointments/", {
        name: name.trim(),
        phone,
        preferred,
        department: unit || undefined,
        doctor: clinician || undefined,
      });
      done(result.id);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main id="website-care" className="visit-flow">
      <a href="#portal-top">← Back to home</a>
      <div className="visit-panel">
        <aside>
          <Icon name="calendar" />
          <h1 id="service-title" tabIndex={-1}>
            Request an appointment
          </h1>
          <p>Reception will call to confirm the doctor and time.</p>
          <ol>
            {steps.map((s, i) => (
              <li
                key={s}
                aria-current={i === step ? "step" : undefined}
                className={i < step ? "finished" : ""}
              >
                <b>{i < step ? "✓" : i + 1}</b>
                <span>{s}</span>
              </li>
            ))}
          </ol>
        </aside>
        {receipt ? (
          <section role="status">
            <h2>Request received</h2>
            <p>
              Appointment request #{receipt} is awaiting confirmation. Your
              preferred time is {date} at {time} IST.
            </p>
            <a className="hs-btn" href="#portal-top">
              Return home
            </a>
          </section>
        ) : (
          <form onSubmit={next}>
            <small>Step {step + 1} of 6</small>
            <h2 aria-live="polite">
              {
                [
                  "Choose a department",
                  "Choose a doctor",
                  "Choose a preferred date",
                  "Choose a preferred time",
                  "Patient details",
                  "Review your request",
                ][step]
              }
            </h2>
            <fieldset disabled={busy} key={step}>
              {step === 0 && (
                <label>
                  Department
                  <select
                    value={unit}
                    onChange={(e) => {
                      setUnit(e.target.value);
                      setClinician("");
                    }}
                  >
                    <option value="">Help me choose</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {step === 1 && (
                <>
                  {doctors.error ? (
                    <p role="alert">{doctors.error}</p>
                  ) : !doctors.value ? (
                    <p role="status">Loading doctors…</p>
                  ) : null}
                  <label>
                    Preferred doctor
                    <select
                      value={clinician}
                      onChange={(e) => setClinician(e.target.value)}
                    >
                      <option value="">Any available doctor</option>
                      {options
                        .filter(
                          (d) =>
                            !unit ||
                            d.department === Number(unit) ||
                            (!d.department &&
                              d.specialty.toLowerCase() ===
                                dept?.name.toLowerCase()),
                        )
                        .map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.display_name} · {d.specialty}
                          </option>
                        ))}
                    </select>
                  </label>
                  {picked && (
                    <p>
                      {picked.credentials} · {picked.specialty}
                    </p>
                  )}
                  <a href="#portal-service-our-doctors">
                    Browse doctor profiles →
                  </a>
                </>
              )}
              {step === 2 && (
                <label>
                  Preferred date
                  <input
                    type="date"
                    required
                    min={clinicDate()}
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                  />
                </label>
              )}
              {step === 3 && (
                <>
                  <label>
                    Preferred time (IST)
                    <input
                      type="time"
                      required
                      value={time}
                      onChange={(e) => setTime(e.target.value)}
                    />
                  </label>
                  <p>This is a preference. No slot has been reserved.</p>
                </>
              )}
              {step === 4 && (
                <>
                  <label>
                    Patient name
                    <input
                      autoComplete="name"
                      required
                      maxLength={150}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </label>
                  <label>
                    Mobile number
                    <input
                      type="tel"
                      required
                      pattern="[0-9]{10}"
                      title="Enter a 10-digit mobile number"
                      autoComplete="tel"
                      placeholder="10-digit mobile number"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                    />
                  </label>
                </>
              )}
              {step === 5 &&
                values.map((v, i) => (
                  <button
                    type="button"
                    key={i}
                    className="visit-review"
                    onClick={() => jump(i)}
                  >
                    <span>
                      {steps[i]}
                      <strong>{v}</strong>
                    </span>
                    Edit
                  </button>
                ))}
              {error && <p role="alert">{error}</p>}
              <div className="visit-controls">
                {step > 0 && (
                  <button type="button" onClick={() => jump(step - 1)}>
                    Back
                  </button>
                )}
                <button
                  className="hs-btn"
                  disabled={busy || (!!clinician && !picked)}
                >
                  {busy
                    ? "Sending…"
                    : step === 5
                      ? "Send appointment request"
                      : "Continue →"}
                </button>
              </div>
            </fieldset>
          </form>
        )}
      </div>
    </main>
  );
}
