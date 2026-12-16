import { useEffect, useRef, useState } from "react";
import { Drawer } from "./frontDesk";
import { Icon, type IconName } from "./icons";
import { post, useResource } from "./live";
import { Data, Form, type Props } from "./workflow";

type Doctor = {
  id: number; name: string; display_name: string; specialty: string; credentials: string; bio: string;
  assistant_id?: number | null; has_assistant: boolean;
  photo: string | null; demo: boolean; subspecialty: string; experience_years: number | null; public_directory: boolean;
};
type Directory = { doctors: Doctor[]; assistants: Record<string, string> };
type Thread = { id: number; doctor: string; other?: string };
type Message = { id: number; text: string; mine: boolean; created_at: string };

function specialtyKey(value: string) {
  return value.trim().replace(/\s+/g, " ").toLocaleLowerCase();
}

function specialtyIcon(key: string): IconName {
  if (/critical|intensive|emergency|trauma/.test(key)) return "bed";
  if (/diagnostic|pathology|radiology/.test(key)) return "lab";
  if (/pediatr|paediatr|family/.test(key)) return "people";
  return "doctor";
}

function DoctorPortrait({ scope, doctor }: { scope: string; doctor: Doctor }) {
  const [failed, setFailed] = useState(false);
  if (!doctor.photo || failed) return <span className="doctor-avatar" aria-hidden="true"><Icon name="doctor" /></span>;
  return <img className="doctor-portrait" src={`/api/v1/${scope}${doctor.photo}`} alt="" loading="lazy"
    width={88} height={88} onError={() => setFailed(true)} />;
}

function Conversation({ scope, thread, close }: { scope: string; thread: Thread; close: () => void }) {
  const path = scope + `consultation-chats/${thread.id}/messages/`;
  const [revision, refresh] = useState(0);
  const messages = useResource<Message[]>(path, revision);
  useEffect(() => {
    const timer = window.setInterval(() => refresh((value) => value + 1), 5000);
    return () => window.clearInterval(timer);
  }, []);
  return <Drawer title={`Consultation chat · ${thread.doctor}`} close={close}>
    <p className="muted">Coordinate virtual consultation scheduling with the assistant. Keep patient and clinical details out of messages.</p>
    <Data state={messages}>{(rows) => rows.length ? <ol className="consultation-messages" aria-label="Recent messages">
      {rows.map((message) => <li key={message.id} className={message.mine ? "message-mine" : ""}>
        <small>{message.mine ? "You" : thread.other ?? "Assistant"} · {new Date(message.created_at).toLocaleString()}</small>
        <p>{message.text}</p>
      </li>)}
    </ol> : <p className="empty-state">No messages yet.</p>}</Data>
    <Form label="Send message" reset submit={async (data) => {
      await post(path, { text: data.get("text") });
      refresh((value) => value + 1);
      return "Message sent.";
    }}>
      <label>Message<textarea name="text" maxLength={1000} required rows={3} /></label>
    </Form>
  </Drawer>;
}

export function DoctorDirectory({ scope, roles, open }: Pick<Props, "scope" | "roles" | "open">) {
  const [specialty, setSpecialty] = useState("");
  const [query, setQuery] = useState("");
  const [experience, setExperience] = useState("");
  const [detail, setDetail] = useState<Doctor>();
  const results = useRef<HTMLHeadingElement>(null);
  const [revision, refresh] = useState(0);
  const [edit, setEdit] = useState<Doctor>();
  const [chat, setChat] = useState<Thread>();
  const [inboxOpen, setInboxOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const canChat = roles.some((role) => ["reception", "doctor", "clinician_reviewer"].includes(role));
  const directory = useResource<Directory>(scope + "doctor-directory/", revision);
  const inbox = useResource<Thread[]>(inboxOpen && canChat ? scope + "consultation-chats/" : null, revision);
  async function start(doctor: Doctor) {
    setError("");
    setPending(true);
    try {
      const thread = await post<{ id: number }>(scope + `doctor-directory/${doctor.id}/chat/`, {});
      setDetail(undefined);
      setChat({ ...thread, doctor: doctor.name });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to open the chat.");
    } finally {
      setPending(false);
    }
  }

  return <section className="doctor-directory" aria-labelledby="our-doctors">
    <div className="doctor-discovery">
      <div className="section-header"><h2 id="our-doctors">Find a doctor</h2>
        {canChat && <button className="action" onClick={() => { refresh((value) => value + 1); setInboxOpen(true); }}>Consultation inbox</button>}
      </div>
      <div className="desk-filters doctor-filters">
        <label className="doctor-search">Search doctors
          <span><Icon name="search" /><input type="search" value={query} onChange={(event) => setQuery(event.target.value)}
            placeholder="Name or specialty" onKeyDown={(event) => {
              if (event.key === "Enter") results.current?.focus();
            }} /></span>
        </label>
        <label>Experience<select value={experience} onChange={(event) => setExperience(event.target.value)}>
          <option value="">Any experience</option><option value="5">5+ years</option>
          <option value="10">10+ years</option><option value="20">20+ years</option>
        </select></label>
      </div>
    </div>
    {notice && <p className="success-message" role="status">{notice}</p>}
    {error && <p className="live-error" role="alert">{error}</p>}
    <Data state={directory}>{({ doctors, assistants }) => {
      const grouped = new Map<string, { label: string; count: number }>();
      for (const doctor of doctors) {
        const key = specialtyKey(doctor.specialty);
        if (!key) continue;
        const group = grouped.get(key);
        if (group) group.count += 1;
        else grouped.set(key, { label: doctor.specialty.trim().replace(/\s+/g, " "), count: 1 });
      }
      const specialties = [...grouped].sort(([, a], [, b]) => a.label.localeCompare(b.label));
      const current = grouped.get(specialty);
      const normalizedQuery = specialtyKey(query);
      const visible = doctors.filter((doctor) =>
        (!current || specialtyKey(doctor.specialty) === specialty)
        && (!experience || (doctor.experience_years ?? -1) >= Number(experience))
        && (!normalizedQuery || [doctor.name, doctor.specialty, doctor.subspecialty].some(
          (value) => specialtyKey(value).includes(normalizedQuery),
        )),
      );
      return <>
        <section className="doctor-specialties" aria-labelledby="doctor-specialties-title">
          <div className="section-header">
            <h2 id="doctor-specialties-title">Doctors by Specialty</h2>
            {doctors.length > 0 && <button className="action" onClick={() => {
              setSpecialty(""); setQuery(""); setExperience("");
              results.current?.focus();
            }}>View all doctors</button>}
          </div>
          {specialties.length ? <div className="doctor-specialty-grid" role="group" aria-label="Filter doctors by specialty">
            {specialties.map(([key, group], index) => <button key={key} type="button"
              className={`doctor-specialty-card specialty-tone-${index % 3}`}
              aria-pressed={key === specialty} aria-controls="doctor-results"
              onClick={() => {
                setSpecialty(key === specialty ? "" : key);
                results.current?.scrollIntoView({ block: "start" });
              }}>
              <span className="doctor-specialty-icon"><Icon name={specialtyIcon(key)} /></span>
              <span><strong>{group.label}</strong><small>{group.count} {group.count === 1 ? "doctor" : "doctors"}</small></span>
            </button>)}
          </div> : <p className="empty-state">No specialties have been added to doctor profiles.</p>}
        </section>
        <section id="doctor-results" aria-labelledby="doctor-results-title">
        <div className="section-header doctor-results-heading">
          <h2 id="doctor-results-title" ref={results} tabIndex={-1}>{current?.label ?? "All doctors"}</h2>
          <p role="status">{visible.length} {visible.length === 1 ? "doctor" : "doctors"}</p>
        </div>
        {visible.length ? <div className="doctor-grid">
          {visible.map((doctor) => <article className="panel doctor-card" key={doctor.id}>
            <header>
              <DoctorPortrait key={doctor.photo} scope={scope} doctor={doctor} />
              <div><h3>{doctor.name}</h3>
                {doctor.specialty && <p>{doctor.specialty}</p>}
                {doctor.subspecialty && <p className="muted">{doctor.subspecialty}</p>}
                {doctor.credentials && <p className="muted">{doctor.credentials}</p>}
                {doctor.experience_years !== null && <p className="doctor-experience">{doctor.experience_years} years of experience</p>}
                {doctor.demo && <small className="muted">Illustrative profile</small>}
              </div>
            </header>
            <div className="row-actions doctor-card-actions">
              <button className="action" onClick={() => setDetail(doctor)}>View profile</button>
              {roles.includes("reception") && <button className="action primary" onClick={() => open("appointments", `doctor-${doctor.id}`)}>Book appointment</button>}
              {canChat && doctor.has_assistant && <button className="action" disabled={pending} onClick={() => void start(doctor)}>Chat with assistant</button>}
              {roles.includes("admin") && <button className="action" onClick={() => setEdit(doctor)}>Edit profile</button>}
            </div>
          </article>)}
        </div> : <p className="empty-state" role="status">{doctors.length ? "No doctors match these filters." : "No active doctors at this facility."}</p>}
        </section>
        {detail && <Drawer title={detail.name} close={() => setDetail(undefined)}>
          <div className="doctor-details">
            <DoctorPortrait scope={scope} doctor={detail} />
            <div>
              <strong>{[detail.specialty, detail.subspecialty].filter(Boolean).join(" · ")}</strong>
              {detail.credentials && <p>{detail.credentials}</p>}
              {detail.experience_years !== null && <p>{detail.experience_years} years of experience</p>}
              {detail.demo && <small className="muted">Illustrative profile</small>}
            </div>
          </div>
          {!detail.demo && detail.bio && <p className="doctor-bio">{detail.bio}</p>}
          <div className="row-actions">
            {roles.includes("reception") && <button className="action primary" onClick={() => open("appointments", `doctor-${detail.id}`)}>Book appointment</button>}
            {canChat && detail.has_assistant && <button className="action" disabled={pending} onClick={() => void start(detail)}>Chat with assistant</button>}
          </div>
          {error && <p className="live-error" role="alert">{error}</p>}
        </Drawer>}
        {edit && <Drawer title={`Edit profile · ${edit.name}`} close={() => setEdit(undefined)}>
          <Form label="Save doctor profile" submit={async (data) => {
            const photo = data.get("photo");
            if (!(photo instanceof File) || !photo.size) data.delete("photo");
            data.set("public_directory", String(data.has("public_directory")));
            await post(scope + `doctor-directory/${edit.id}/profile/`, data);
            setEdit(undefined);
            setNotice("Doctor profile saved.");
            refresh((value) => value + 1);
            return "";
          }}>
            <label>Display name<input name="display_name" defaultValue={edit.display_name} maxLength={150} /></label>
            <label>Specialty<input name="specialty" defaultValue={edit.specialty} maxLength={150} /></label>
            <label>Subspecialty<input name="subspecialty" defaultValue={edit.subspecialty} maxLength={150} /></label>
            <label>Years of experience<input type="number" name="experience_years" min={0} max={80} defaultValue={edit.experience_years ?? ""} /></label>
            <label>Profile photo (PNG or JPEG)<input type="file" name="photo" accept="image/png,image/jpeg" /></label>
            <label>Credentials<input name="credentials" defaultValue={edit.credentials} maxLength={150} /></label>
            <label>About the doctor<textarea name="bio" defaultValue={edit.bio} maxLength={1000} /></label>
            <label><input type="checkbox" name="public_directory" defaultChecked={edit.public_directory} /> Publish name, photo, specialty, credentials and bio on the public directory</label>
            <label>Consultation assistant<select name="assistant_id" defaultValue={edit.assistant_id ?? ""}>
              <option value="">No assistant assigned</option>
              {Object.entries(assistants).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select></label>
          </Form>
        </Drawer>}
      </>;
    }}</Data>
    {inboxOpen && <Drawer title="Consultation inbox" close={() => setInboxOpen(false)}>
      <Data state={inbox}>{(threads) => threads.length ? <ul className="consultation-inbox">{threads.map((thread) =>
        <li key={thread.id}><button className="action" onClick={() => { setInboxOpen(false); setChat(thread); }}>
          {thread.doctor} · {thread.other}
        </button></li>)}</ul> : <p className="empty-state">No consultation conversations yet.</p>}</Data>
    </Drawer>}
    {chat && <Conversation key={chat.id} scope={scope} thread={chat} close={() => setChat(undefined)} />}
  </section>;
}
