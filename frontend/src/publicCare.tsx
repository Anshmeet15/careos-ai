import { useState } from "react";
import { Icon } from "./icons";
import { useResource } from "./live";
import { serviceHash as go, type PatientDoctor } from "./patientPortal";
import { brand } from "./hospitalConfig";
import building from "./hospital-exterior.webp";
import "./doctorDirectoryPublic.css";

type Unit = { id: number; name: string };
type Props = {
  departments: Unit[];
  book: (doctor?: number, unit?: number) => void;
  featured?: boolean;
  profile?: number;
  unit?: number;
};

function Portrait({ doctor, initials = false }: { doctor: PatientDoctor; initials?: boolean }) {
  const [error, fail] = useState(false);
  return doctor.has_photo && !error ? (
    <img loading="lazy" alt="" onError={() => fail(true)}
      src={"/api/v1/hospital/doctors/" + doctor.id + "/photo/"} />
  ) : <span className="portrait-empty" aria-hidden="true">{initials
    ? doctor.display_name.replace(/^Dr\.?\s+/i, "").trim().split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase()
    : <Icon name="doctor" />}</span>;
}

const availability = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
});

function Opening({ doctor }: { doctor: PatientDoctor }) {
  return doctor.next_opening ? <p className="directory-opening">
    <Icon name="calendar" /> <span>Next listed opening<br />
      <time dateTime={doctor.next_opening}>{availability.format(new Date(doctor.next_opening))} IST</time>
    </span>
  </p> : null;
}

export function Directory({ departments, book, featured = false, profile, unit }: Props) {
  const [revision, refresh] = useState(0);
  const directory = useResource<PatientDoctor[]>("hospital/appointments/", revision);
  const [dept, setDept] = useState(unit || 0);
  const [doctorId, setDoctor] = useState(0);
  const doctors = directory.value ?? [];
  const department = departments.find((row) => row.id === dept);
  const available = dept ? doctors.filter((doctor) => doctor.department === dept) : doctors;
  const activeDoctorId = dept && available.length === 1 ? available[0].id : doctorId;
  const rows = activeDoctorId ? available.filter((doctor) => doctor.id === activeDoctorId) : available;
  const filtered = Boolean(dept || activeDoctorId);
  const doctor = doctors.find((row) => row.id === profile);
  const nameFor = (id?: number) => departments.find((row) => row.id === id)?.name;
  const orderedRows = [...rows].sort((a, b) =>
    (nameFor(a.department) ?? "").localeCompare(nameFor(b.department) ?? "") ||
    a.display_name.localeCompare(b.display_name));

  function selectDepartment(value: number) {
    setDept(value);
    setDoctor(0);
  }
  function clear() {
    if (unit) window.location.hash = go("our-doctors");
    selectDepartment(0);
  }
  const loading = directory.error ? <div className="directory-empty" role="alert">
    <p>Doctor profiles are currently unavailable.</p>
    {!featured && <button type="button" className="hs-btn hs-outline" onClick={() => refresh((value) => value + 1)}>Try again</button>}
  </div> : !directory.value ? <p role="status" className="directory-empty">Loading doctors…</p> : null;

  if (profile) {
    const profileDepartment = nameFor(doctor?.department);
    return <section className="doctor-public-directory doctor-detail hs-wrap hs-section">
      <a className="directory-back" href={go("our-doctors")}>All doctors</a>
      {loading || (doctor ? <article className="directory-profile">
        <Portrait key={doctor.id} doctor={doctor} />
        <div>
          {doctor.demo && <small>Fictional demo profile</small>}
          <h1 id="service-title" tabIndex={-1}>{doctor.display_name}</h1>
          <h2>{doctor.specialty || "Doctor"}</h2>
          {profileDepartment && <p><strong>Department</strong> · {profileDepartment}</p>}
          {doctor.credentials && <p><strong>Qualifications</strong> · {doctor.credentials}</p>}
          {doctor.subspecialty && <p><strong>Subspecialty</strong> · {doctor.subspecialty}</p>}
          {doctor.bio && <p>{doctor.bio}</p>}
          <Opening doctor={doctor} />
          <p>Reception confirms appointment requests by phone.</p>
          <button className="hs-btn" type="button" onClick={() => book(doctor.id, doctor.department)}>Book Appointment</button>
        </div>
      </article> : <p className="directory-empty" role="status">This profile is unavailable.</p>)}
    </section>;
  }

  if (featured) return <section className="care-hub-panel medical-directory">
    <div className="care-hub-title"><h2>Find Your Doctor</h2><a href={go("our-doctors")}>View all →</a></div>
    {loading || (!doctors.length && <p className="care-hub-empty" role="status">Doctor profiles are currently unavailable.</p>)}
    <div className="specialists">
      {[...doctors].sort((a, b) => Number(a.demo) - Number(b.demo) ||
        Number(b.has_photo) - Number(a.has_photo)).slice(0, 4).map((item) => <article key={item.id}>
        <a href={"#portal-doctor-" + item.id}><Portrait doctor={item} initials /><h3>{item.display_name}</h3></a>
        <p>{[nameFor(item.department), item.specialty].filter((value, index, values) => value && values.indexOf(value) === index).join(" · ")}</p>
        {item.demo && <small>Fictional demo profile</small>}
        <div><button className="hs-btn" type="button" onClick={() => book(item.id, item.department)}>Book Appointment</button></div>
      </article>)}
    </div>
  </section>;

  const info = unit ? brand.departments[department?.name ?? ""] : undefined;
  return <section className="doctor-public-directory hs-wrap hs-section">
    {unit && <a className="directory-back" href={go("our-doctors")}>All departments</a>}
    <header className="directory-heading">
      <div>
        <h1 id="service-title" tabIndex={-1}>{unit ? department?.name || "Department specialists" : "Find the Right Doctor"}</h1>
        {!filtered && <p>{info?.description || "Expert care starts with the right specialist."}</p>}
      </div>
      {!filtered && <a className="hs-btn hs-outline" href={go("appointments")}>Request an appointment</a>}
    </header>

    <div className="directory-filters">
      {!unit && <label>Department<select value={dept} onChange={(event) => selectDepartment(Number(event.target.value))}>
        <option value={0}>All departments</option>
        {departments.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
      </select></label>}
      <label>Doctor<select value={activeDoctorId} disabled={!available.length} onChange={(event) => setDoctor(Number(event.target.value))}>
        {(!dept || available.length !== 1) && <option value={0}>{available.length ? "All doctors" : "No doctors available"}</option>}
        {available.map((row) => <option key={row.id} value={row.id}>{row.display_name}</option>)}
      </select></label>
      <div className="directory-actions">
        <button className="hs-btn hs-outline" type="button" onClick={clear}>Clear filters</button>
      </div>
    </div>

    <section className="directory-results" aria-label="Doctors">
      {!filtered && <h2>Doctors</h2>}
      {loading || ((!filtered || rows.length === 0) && <p role="status" className={rows.length ? "directory-count" : "directory-empty"}>
        {rows.length ? rows.length + (rows.length === 1 ? " doctor found" : " doctors found") :
          (doctors.length ? "No doctors match these filters." : "There are no published doctor profiles.")}
      </p>)}
      <div className="directory-results-grid">
        {orderedRows.map((item) => <article className="directory-result" key={item.id}>
          <div className="directory-result-header">
            <Portrait doctor={item} initials />
            <div>
              <h3>{item.display_name}</h3>
              {item.specialty && <p className="directory-specialty">{item.specialty}</p>}
            </div>
          </div>
          {nameFor(item.department) && <p className="directory-department-label">Department · {nameFor(item.department)}</p>}
          {item.demo && <small>Fictional demo profile</small>}
          <Opening doctor={item} />
          <div className="directory-actions">
            <a className="hs-btn hs-outline" href={"#portal-doctor-" + item.id}>View Profile</a>
            <button className="hs-btn" type="button" onClick={() => book(item.id, item.department)}>Book Appointment</button>
          </div>
        </article>)}
      </div>
    </section>
  </section>;
}
