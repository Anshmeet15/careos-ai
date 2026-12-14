import { useState } from "react";
import { post, useResource } from "./live";
import { Data, Form, type Props } from "./workflow";

export type Doctor = {
  id: number;
  name: string;
  specialty: string;
  location: string;
  unit: string;
  department: number;
  weekly: string[];
  slots: string[];
  exceptions?: Record<string, string>;
  minutes: number;
  staff_only: boolean;
  conflicts?: number[];
};
export type Entry = {
  id: number;
  visit: number;
  kind: string;
  title: string;
  instructions: string;
  status: string;
  day: string;
  clinician: number | null;
  published: boolean;
  updated: string;
  file: boolean;
  regimen: Record<string, string>;
};
export const days = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export function AccessPanel({ path }: { path: string }) {
  const [rev, refresh] = useState(0);
  const [link, setLink] = useState("");
  const state = useResource<{
    username: string;
    status: string;
    correction: boolean;
    manage: boolean;
  }>(path, rev);
  return (
    <section className="panel">
      <h2>Patient portal</h2>
      <Data state={state}>
        {(a) => (
          <>
            <p>
              {a.status} {a.username && " · User ID " + a.username}
            </p>
            {a.correction && (
              <p role="status">
                Profile review requested. Verify corrections with the patient.
              </p>
            )}
            {a.manage ? (
              <Form
                label={
                  a.username ? "Apply verified action" : "Enable patient portal"
                }
                reset
                submit={async (data) => {
                  setLink("");
                  const result = await post<{ code?: string }>(path, {
                    verified: true,
                    action: data.get("action"),
                  });
                  if (result.code)
                    setLink(
                      location.origin +
                        "/?patient=1&access=existing#activate=" +
                        result.code,
                    );
                  refresh((n) => n + 1);
                  return "Access updated.";
                }}
              >
                <label>
                  Action
                  <select name="action">
                    <option value="invite">
                      Issue invitation and revoke previous login
                    </option>
                    {a.username && (
                      <option value="disable">Disable access</option>
                    )}
                    {a.correction && (
                      <option value="resolved">
                        Mark profile review resolved
                      </option>
                    )}
                  </select>
                </label>
                <label>
                  <input type="checkbox" required /> I verified identity in
                  person against this patient record.
                </label>
              </Form>
            ) : (
              <p>
                Ask a reception administrator to verify identity and issue
                access.
              </p>
            )}
            {link && (
              <label>
                Give the patient their User ID and this private link. Valid once
                for 30 minutes.
                <input
                  readOnly
                  value={link}
                  onFocus={(e) => e.target.select()}
                />
                <button className="action" onClick={() => setLink("")}>
                  Hide invitation
                </button>
              </label>
            )}
          </>
        )}
      </Data>
    </section>
  );
}

export function Hours({
  scope,
  departments,
  roles,
}: Pick<Props, "scope" | "departments" | "roles">) {
  const [rev, refresh] = useState(0);
  const path = scope + "hours/";
  const state = useResource<Doctor[]>(path, rev);
  return (
    <details className="panel">
      <summary>OPD hours & schedule conflicts</summary>
      <Data state={state}>
        {(rows) =>
          rows.map((d) => (
            <details key={d.id}>
              <summary>
                {d.name} · {d.location || "Hours unavailable"}{" "}
                {d.conflicts?.length
                  ? " · Review visits " + d.conflicts.join(", ")
                  : ""}
              </summary>
              {roles.includes("admin") ? (
                <Form
                  label="Save OPD hours"
                  submit={async (data) => {
                    const exceptions: Record<string, string> = {};
                    for (const line of String(data.get("overrides"))
                      .split("\n")
                      .filter((x) => x.trim())) {
                      const [day, ...ranges] = line.trim().split(/\s+/);
                      exceptions[day] = ranges.join(" ");
                    }
                    await post(path, {
                      doctor: d.id,
                      location: data.get("location"),
                      department: data.get("department"),
                      minutes: data.get("minutes"),
                      weekly: days.map((day) => data.get(day)),
                      exceptions,
                      staff_only: data.has("staff"),
                    });
                    refresh((n) => n + 1);
                    return "Hours saved. Review any affected visits above.";
                  }}
                >
                  <label>
                    Department
                    <select
                      required
                      name="department"
                      defaultValue={d.department}
                    >
                      {departments.map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    OPD location
                    <input required name="location" defaultValue={d.location} />
                  </label>
                  <label>
                    Minutes per visit
                    <input
                      type="number"
                      required
                      min="5"
                      max="240"
                      name="minutes"
                      defaultValue={d.minutes || 20}
                    />
                  </label>
                  <p>
                    Use IST ranges such as 09:00-12:00 13:00-16:00. Leave closed
                    days blank.
                  </p>
                  {days.map((day, i) => (
                    <label key={day}>
                      {day}
                      <input name={day} defaultValue={d.weekly[i]} />
                    </label>
                  ))}
                  <label>
                    Overrides, one per line. Enter YYYY-MM-DD alone for leave or
                    add replacement hours.
                    <textarea
                      name="overrides"
                      defaultValue={Object.entries(d.exceptions || {})
                        .map((e) => e.join(" "))
                        .join("\n")}
                    />
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      name="staff"
                      defaultChecked={d.staff_only}
                    />{" "}
                    Staff bookings only
                  </label>
                </Form>
              ) : (
                d.weekly.map((h, i) => (
                  <p key={i}>
                    {days[i]} · {h || "Closed"}
                  </p>
                ))
              )}
            </details>
          ))
        }
      </Data>
    </details>
  );
}

const kinds = [
  "Summary",
  "Follow-up",
  "Team",
  "Procedure",
  "Inpatient",
  "Discharge medicine",
  "Discharge summary",
  "Archive",
];
const states: Record<string, string[]> = {
  Procedure: ["Scheduled", "Completed", "Cancelled"],
  Team: ["Primary", "Admitting", "Consulting", "Operating", "Former"],
  "Follow-up": ["Due"],
};
states.Inpatient = states["Discharge medicine"] = [
  "Active",
  "Held",
  "Discontinued",
  "Completed",
];

export function Publisher({ path }: { path: string }) {
  const [rev, refresh] = useState(0);
  const [edit, select] = useState<Entry>();
  const [kind, change] = useState(kinds[0]);
  const [preview, show] = useState("");
  const state = useResource<{
    entries: Entry[];
    doctors: Doctor[];
    followups: { id: number; due_date: string }[];
    procedures: { id: number; procedure: string; starts_at: string }[];
  }>(path, rev);
  function choose(e?: Entry) {
    select(e);
    change(e?.kind || kinds[0]);
    show("");
  }
  return (
    <details className="panel">
      <summary>Patient 360° · Publish to patient</summary>
      <Data state={state}>
        {(data) => (
          <>
            {data.entries.map((e) => (
              <p key={e.id}>
                {e.day} · {e.kind} · {e.title} ·{" "}
                {e.published ? "Published" : "Private"}
                {e.file && (
                  <a href={"/api/v1/" + path + e.id + "/"}>
                    {" "}
                    Review original PDF{" "}
                  </a>
                )}
                <button
                  className="action"
                  type="button"
                  onClick={() => choose(e)}
                >
                  Review / edit
                </button>
              </p>
            ))}
            <button className="action" type="button" onClick={() => choose()}>
              New entry
            </button>
            <Form
              key={(edit?.id || 0) + "-" + rev + "-" + kind}
              label="Save decision"
              submit={async (form) => {
                form.set("kind", kind);
                if (edit) {
                  form.set("id", String(edit.id));
                  form.set("updated", edit.updated);
                }
                for (const field of ["theatre", "followup"])
                  if (!form.get(field)) form.delete(field);
                if (!form.get("end")) form.delete("end");
                if (!form.get("clinician")) form.delete("clinician");
                if (!(form.get("file") as File)?.size) form.delete("file");
                await post(path, form);
                choose();
                refresh((n) => n + 1);
                return "Saved.";
              }}
            >
              <label>
                Record type
                <select
                  disabled={!!edit}
                  value={kind}
                  onChange={(e) => {
                    change(e.target.value);
                    show("");
                  }}
                >
                  {kinds.map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              {!edit && kind === "Follow-up" && (
                <select aria-label="Linked follow-up" name="followup">
                  <option value="">New follow-up</option>
                  {data.followups.map((f) => (
                    <option key={f.id} value={f.id}>
                      Link #{f.id} due {f.due_date}
                    </option>
                  ))}
                </select>
              )}
              {!edit && kind === "Procedure" && (
                <select aria-label="Linked theatre booking" name="theatre">
                  <option value="">No theatre booking</option>
                  {data.procedures.map((t) => (
                    <option key={t.id} value={t.id}>
                      Link #{t.id} · {t.procedure} · {t.starts_at}
                    </option>
                  ))}
                </select>
              )}
              <label>
                {kind === "Archive"
                  ? "Report type and source"
                  : kind === "Procedure"
                    ? "Procedure and category"
                    : kind.includes("medicine") || kind === "Inpatient"
                      ? "Medicine and strength"
                      : "Patient-facing title"}
                <input name="title" required defaultValue={edit?.title} />
              </label>
              <label>
                {kind === "Follow-up" ? "Due date" : "Record date"}
                <input
                  required
                  type="date"
                  name="day"
                  defaultValue={edit?.day}
                />
              </label>
              <label>
                Status or role
                <select name="status" defaultValue={edit?.status}>
                  {(states[kind] || ["Recorded"]).map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              {["Team", "Procedure"].includes(kind) && (
                <label>
                  Clinician
                  <select
                    name="clinician"
                    required
                    defaultValue={edit?.clinician || ""}
                  >
                    <option value="">Select clinician</option>
                    {data.doctors.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {kind === "Archive" && !edit && (
                <label>
                  Original PDF
                  <input
                    type="file"
                    accept="application/pdf"
                    name="file"
                    required
                  />
                </label>
              )}
              {["Inpatient", "Discharge medicine"].includes(kind) &&
                ["strength", "dose", "route", "frequency", "end"].map((k) => (
                  <label key={k}>
                    {k === "end" ? "End date" : k}
                    <input
                      type={k === "end" ? "date" : "text"}
                      name={k}
                      defaultValue={edit?.regimen[k]}
                    />
                  </label>
                ))}
              <label>
                Patient instructions{" "}
                {["Inpatient", "Discharge medicine"].includes(kind) &&
                  "including dose, route, frequency and start/end dates"}
                <textarea
                  name="instructions"
                  required
                  defaultValue={edit?.instructions}
                />
              </label>
              <button
                type="button"
                className="action"
                onClick={(e) => {
                  const f = new FormData(e.currentTarget.form!);
                  show(
                    ["day", "title", "status", "instructions"]
                      .map((k) => f.get(k))
                      .join(" · "),
                  );
                }}
              >
                Preview text
              </button>
              {preview && <p>{preview}</p>}
              <label>
                Visibility
                <select name="published" defaultValue="">
                  <option value="false">
                    {edit?.published ? "Withdraw" : "Private draft"}
                  </option>
                  <option value="true">Authorize and publish to patient</option>
                </select>
              </label>
            </Form>
          </>
        )}
      </Data>
    </details>
  );
}

export function ArchiveQueue({ scope }: { scope: string }) {
  const [rev, refresh] = useState(0);
  const path = scope + "archive-intake/";
  const rows = useResource<
    {
      id: number;
      source: string;
      external_id: string;
      day: string;
      category: string;
    }[]
  >(path, rev);
  return (
    <details className="panel">
      <summary>Historical PDFs · reconciliation queue</summary>
      <Form
        label="Stage for review"
        reset
        submit={async (data) => {
          await post(path, data);
          refresh((n) => n + 1);
          return "Source checked.";
        }}
      >
        <label>
          Source system
          <input name="source" required />
        </label>
        <label>
          Stable source ID
          <input name="external_id" required />
        </label>
        <label>
          Report date
          <input name="day" type="date" required />
        </label>
        <label>
          Category
          <input name="category" required />
        </label>
        <label>
          Original PDF
          <input name="file" type="file" accept="application/pdf" required />
        </label>
      </Form>
      <Data state={rows}>
        {(items) =>
          items.length ? (
            items.map((i) => (
              <Form
                key={i.id}
                label="Link private draft"
                submit={async (data) => {
                  await post(path, {
                    intake: i.id,
                    patient: data.get("patient"),
                    visit: data.get("visit"),
                    verified: true,
                  });
                  refresh((n) => n + 1);
                  return "Sent for clinician review.";
                }}
              >
                <h3>
                  {i.source} · {i.external_id} · {i.day} · {i.category}
                </h3>
                <label>
                  Patient number (digits only)
                  <input name="patient" type="number" min="1" required />
                </label>
                <label>
                  Visit number (digits only)
                  <input name="visit" type="number" min="1" required />
                </label>
                <label>
                  <input type="checkbox" required /> I verified both identifiers
                  against the source document. Leave uncertain matches in this
                  queue.
                </label>
              </Form>
            ))
          ) : (
            <p>No unmatched files.</p>
          )
        }
      </Data>
    </details>
  );
}
