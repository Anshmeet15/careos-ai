import { useState } from "react";
import { Icon } from "./icons";
import { useResource } from "./live";
import { serviceHash as go, type PatientDoctor } from "./patientPortal";
import { brand } from "./hospitalConfig";
import building from "./hospital-exterior.webp";

type Unit = { id: number; name: string };
type Props = {
  departments: Unit[];
  book: (doctor?: number, unit?: number) => void;
};
function portrait(d: PatientDoctor) {
  return d.has_photo ? (
    <img
      loading="lazy"
      alt=""
      src={"/api/v1/hospital/doctors/" + d.id + "/photo/"}
    />
  ) : (
    <span className="portrait-empty">
      <Icon name="doctor" />
    </span>
  );
}
function belongs(d: PatientDoctor, unit: Unit) {
  return d.department
    ? d.department === unit.id
    : d.specialty.toLowerCase() === unit.name.toLowerCase();
}
export function Directory({
  departments,
  book,
  featured = false,
  profile,
  unit,
  selected,
}: Props & {
  featured?: boolean;
  profile?: number;
  unit?: number;
  selected?: number;
}) {
  const directory = useResource<PatientDoctor[]>("hospital/appointments/");
  const [search, query] = useState(""),
    [specialty, filter] = useState(""),
    [experience, years] = useState(0),
    [dept, select] = useState(String(unit || selected || ""));
  const doctors = directory.value || [];
  const department = departments.find((u) => u.id === Number(dept));
  const rows = doctors.filter(
    (d) =>
      (!department || belongs(d, department)) &&
      (!specialty || specialty === d.specialty) &&
      (!experience || (d.experience_years || 0) >= experience) &&
      [d.display_name, d.specialty, d.subspecialty, d.credentials]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  const doctor = doctors.find((d) => d.id === profile);
  const loading = directory.error ? (
    <p role="alert">{directory.error}</p>
  ) : !directory.value ? (
    <p role="status">Loading specialists…</p>
  ) : null;
  if (featured && !doctors.length) return null;
  if (profile)
    return (
      <section className="doctor-detail hs-wrap hs-section">
        <a href={go("our-doctors")}>← All doctors</a>
        {loading ||
          (doctor ? (
            <article>
              {portrait(doctor)}
              <div>
                <small>
                  {doctor.demo ? "Fictional demo profile" : "Doctor profile"}
                </small>
                <h1 id="service-title" tabIndex={-1}>
                  {doctor.display_name}
                </h1>
                <h2>{doctor.specialty}</h2>
                <p>
                  {[
                    doctor.credentials,
                    doctor.subspecialty,
                    doctor.experience_years != null &&
                      doctor.experience_years + " years of experience",
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                {doctor.next_opening ? (
                  <p>
                    Next listed opening ·{" "}
                    {new Date(doctor.next_opening).toLocaleString("en-IN", {
                      timeZone: "Asia/Kolkata",
                    })}{" "}
                    IST
                  </p>
                ) : (
                  <p>Contact reception for availability.</p>
                )}
                <p>Reception confirms appointment requests by phone.</p>
                <button
                  className="hs-btn"
                  onClick={() => book(doctor.id, doctor.department)}
                >
                  Book Appointment
                </button>
              </div>
            </article>
          ) : (
            <p>This profile is unavailable.</p>
          ))}
      </section>
    );
  const info = department && brand.departments[department.name];
  return (
    <section className="hs-wrap hs-section medical-directory">
      {unit && department && (
        <div className="department-overview">
          <img src={info?.image || building} alt="" />
          <div>
            <a href="#portal-departments">← All departments</a>
            <h1 id="service-title" tabIndex={-1}>
              {department.name}
            </h1>
            <p>{info?.description}</p>
            <p>{info?.more}</p>
            <button className="hs-btn" onClick={() => book(undefined, unit)}>
              Request an appointment
            </button>
          </div>
        </div>
      )}
      <div className="care-heading">
        <div>
          <span className="eyebrow">
            {featured ? "Our specialists" : "Doctor directory"}
          </span>
          {featured ? (
            <h2>Meet our doctors</h2>
          ) : unit ? (
            <h2>Department specialists</h2>
          ) : (
            <h1 id="service-title" tabIndex={-1}>
              Our Doctors
            </h1>
          )}
        </div>
        {featured ? (
          <a href={go("our-doctors")}>All doctors →</a>
        ) : (
          <a href={go("appointments")}>Book without choosing a doctor →</a>
        )}
      </div>
      {!featured && (
        <div className="care-filters">
          <label>
            Search doctors
            <input
              type="search"
              placeholder="Name or specialty"
              value={search}
              onChange={(e) => query(e.target.value)}
            />
          </label>
          {!unit && (
            <label>
              Department
              <select value={dept} onChange={(e) => select(e.target.value)}>
                <option value="">All departments</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Specialty
            <select value={specialty} onChange={(e) => filter(e.target.value)}>
              <option value="">All specialties</option>
              {[...new Set(doctors.map((d) => d.specialty).filter(Boolean))]
                .sort()
                .map((s) => (
                  <option key={s}>{s}</option>
                ))}
            </select>
          </label>
          <label>
            Experience
            <select
              value={experience}
              onChange={(e) => years(Number(e.target.value))}
            >
              <option value={0}>Any experience</option>
              {[5, 10, 15, 20].map((n) => (
                <option key={n} value={n}>
                  {n}+ years
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {loading ||
        (!rows.length && (
          <p role="status">
            No listed matches. Reception can help you choose a doctor.
          </p>
        ))}
      <div className="specialists">
        {rows.slice(0, featured ? 4 : undefined).map((d) => (
          <article key={d.id}>
            <a href={"#portal-doctor-" + d.id}>
              {portrait(d)}
              <h3>{d.display_name}</h3>
            </a>
            <p>{d.specialty}</p>
            <span>
              {[
                d.credentials,
                d.experience_years != null && d.experience_years + " years",
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
            {d.demo && <small>Fictional demo profile</small>}
            <div>
              <a href={"#portal-doctor-" + d.id}>View profile</a>
              <button
                className="hs-btn"
                onClick={() => book(d.id, department?.id || d.department)}
              >
                Book visit
              </button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
