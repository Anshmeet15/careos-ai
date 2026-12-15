import { useEffect, useRef, useState, type FormEvent } from "react";
import { post, useResource } from "./live";
import { Icon } from "./icons";
import { clinicDate } from "./workflow";
import type { PatientDoctor } from "./patientPortal";
import { Directory } from "./publicCare";

export const appointmentSteps = ["Department & doctor", "Day & time", "Your details"];
const timeFormat = new Intl.DateTimeFormat("en-IN", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: "Asia/Kolkata",
});
const visitFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "full",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});
const dayFormat = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "full",
  timeZone: "Asia/Kolkata",
});
type Slots = { starts_at: string[] };

export function GuestVisit({
  departments,
  directory,
  selected,
  doctor,
}: {
  departments: { id: number; name: string }[];
  directory: { value?: PatientDoctor[]; error?: string };
  selected?: number;
  doctor?: number;
}) {
  const [department, setDepartment] = useState(selected);
  const [clinician, setClinician] = useState(doctor);
  const [chosenDate, setDate] = useState("");
  const [chosenSlot, setSlot] = useState("");
  const [preferredTime, setPreferredTime] = useState("");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [step, move] = useState(doctor ? 1 : 0);
  const [error, fail] = useState("");
  const [busy, setBusy] = useState(false);
  const [receipt, done] = useState<{ id: number; time: string }>();
  const [revision, refreshSlots] = useState(0);

  const schedule = useResource<Slots>(
    clinician && step > 0 && !receipt ? `hospital/doctors/${clinician}/slots/` : null,
    revision,
  );
  const flow = useRef<HTMLElement>(null);
  useEffect(() => {
    const heading = flow.current?.querySelector<HTMLElement>(
      step === 0 ? "#service-title" : ".visit-step-title",
    );
    heading?.scrollIntoView({ block: "start" });
    heading?.focus({ preventScroll: true });
  }, [step, receipt]);

  const picked = directory.value?.find((d) => d.id === clinician);
  const unit = department || picked?.department;
  const dept = departments.find((d) => d.id === unit);
  const days = [...new Set(schedule.value?.starts_at.map((slot) => slot.slice(0, 10)))];
  const date = clinician ? (days.includes(chosenDate) ? chosenDate : days[0] || "") : chosenDate || clinicDate();
  const slots = schedule.value?.starts_at.filter((slot) => slot.startsWith(date)) || [];
  const preferred = clinician ? chosenSlot : `${date}T${preferredTime}:00+05:30`;

  function goTo(index: number) {
    move(index);
    fail("");
  }

  function chooseDoctor(id?: number, departmentId?: number) {
    setDepartment(departmentId);
    setClinician(id);
    setDate("");
    setSlot("");
    setPreferredTime("");
    goTo(1);
  }

  async function next(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (!(Date.parse(preferred) > Date.now()) || (clinician && !slots.includes(chosenSlot))) {
      move(1);
      fail("Choose an available future time.");
      return;
    }
    if (step === 1) {
      goTo(2);
      return;
    }
    if (!name.trim()) {
      fail("Please enter your name.");
      return;
    }
    setBusy(true);
    fail("");
    try {
      const { id } = await post<{ id: number }>("hospital/appointments/", {
        name: name.trim(),
        phone,
        department: unit,
        doctor: clinician,
        ...(clinician ? { slot: chosenSlot } : { preferred }),
      });
      done({ id, time: preferred });
    } catch (e) {
      if (clinician && e instanceof Error && e.message.startsWith("That slot is no longer available")) {
        setSlot("");
        refreshSlots((value) => value + 1);
        move(1);
      }
      fail((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (step === 0) return (
    <main id="website-care" ref={flow}>
      <Directory booking directory={directory} departments={departments}
        selected={selected} book={chooseDoctor} />
    </main>
  );

  return (
    <main id="website-care" className="visit-flow" ref={flow}>
      <a href="#portal-top">← Back to home</a>
      <div className="visit-panel">
        <aside>
          <Icon name="calendar" />
          <h1 id="service-title" tabIndex={-1}>Request an appointment</h1>
          <p>Reception will call to confirm your visit.</p>
          <ol>
            {appointmentSteps.map((label, index) => (
              <li key={label} aria-current={index === step ? "step" : undefined} className={index < step ? "finished" : ""}>
                <b>{index < step ? "✓" : index + 1}</b>
                <span>{label}</span>
              </li>
            ))}
          </ol>
        </aside>
        {receipt ? (
          <section role="status">
            <h2 className="visit-step-title" tabIndex={-1}>Request received</h2>
            <p>Appointment request #{receipt.id} is awaiting confirmation. Your requested time is {visitFormat.format(new Date(receipt.time))} IST.</p>
            <a className="hs-btn" href="#portal-top">Return home</a>
          </section>
        ) : (
          <form onSubmit={next}>
            <small>Step {step + 1} of {appointmentSteps.length}</small>
            <h2 className="visit-step-title" tabIndex={-1}>{appointmentSteps[step]}</h2>
            <fieldset disabled={busy} key={step}>
              {step === 1 && (
                clinician ? (
                  <>
                    {picked && <div className="visit-summary">
                      <strong>{picked.display_name}</strong>
                      <span>{dept?.name || picked.specialty}</span>
                    </div>}
                    {schedule.error ? (
                      <div role="alert">
                        <p>{schedule.error}</p>
                        <button type="button" onClick={() => refreshSlots((value) => value + 1)}>Retry</button>
                      </div>
                    ) : !schedule.value ? <p role="status">Checking available times…</p> : !days.length ? (
                      <div>
                        <p>This doctor has no available slots for online requests.</p>
                        <button type="button" onClick={() => chooseDoctor(undefined, dept?.id)}>Ask reception to help</button>
                      </div>
                    ) : (
                      <>
                        <label>
                          Appointment date
                          <select value={date} onChange={(event) => {
                            setDate(event.target.value);
                            setSlot("");
                            fail("");
                          }}>
                            {days.map((day) => (
                              <option key={day} value={day}>
                                {dayFormat.format(new Date(day + "T00:00:00+05:30"))}
                              </option>
                            ))}
                          </select>
                        </label>
                        <div className="visit-slot-label">Available times · IST</div>
                        <div className="visit-slots" role="group" aria-label="Available times">
                          {slots.map((slot) => (
                            <button type="button" key={slot} aria-pressed={chosenSlot === slot}
                              onClick={() => { setSlot(slot); fail(""); }}>
                              {timeFormat.format(new Date(slot))}
                            </button>
                          ))}
                        </div>
                      </>
                    )}
                  </>
                ) : (
                  <>
                    <label>
                      Preferred date
                      <input type="date" required min={clinicDate()} value={date}
                        onChange={(event) => setDate(event.target.value)} />
                    </label>
                    <label>
                      Preferred time (IST)
                      <input type="time" required value={preferredTime} onChange={(event) => setPreferredTime(event.target.value)} />
                    </label>
                    <p>Reception will suggest a doctor and confirm a time.</p>
                  </>
                )
              )}
              {step === 2 && (
                <>
                  <div className="visit-summary">
                    <strong>{picked?.display_name || "Doctor to be confirmed"}{dept ? ` · ${dept.name}` : ""}</strong>
                    <span>{visitFormat.format(new Date(preferred))} IST</span>
                  </div>
                  <label>
                    Patient name
                    <input autoComplete="name" required maxLength={150} value={name}
                      onChange={(event) => setName(event.target.value)} />
                  </label>
                  <label>
                    Mobile number
                    <input type="tel" required pattern="[0-9]{10}" title="Enter a 10-digit mobile number"
                      autoComplete="tel" placeholder="10-digit mobile number" value={phone}
                      onChange={(event) => setPhone(event.target.value)} />
                  </label>
                </>
              )}
              {error && <p role="alert">{error}</p>}
              <div className="visit-controls">
                <button type="button" onClick={() => {
                  if (step === 2 && clinician) refreshSlots((value) => value + 1);
                  goTo(step - 1);
                }}>{step === 1 ? "Back to doctors" : "Back"}</button>
                <button className="hs-btn" type="submit" disabled={busy || (!!clinician && !slots.includes(chosenSlot))}>
                  {busy ? "Sending…" : step === 2 ? "Send appointment request" : "Continue →"}
                </button>
              </div>
            </fieldset>
          </form>
        )}
      </div>
    </main>
  );
}
