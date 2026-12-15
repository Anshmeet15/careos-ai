import { useRef, useState, type FormEvent } from "react";
import { Icon } from "./icons";
import { post, useResource } from "./live";
import "./surgeries.css";

const endpoint = "hospital/surgeries/";
type Options = { groups: Record<string, string[]>; reasons: string[]; unsure: string };
const drawings: Record<string, string> = {
  "General surgery": "M7 2v4c0 3-3 5-3 10l1 6m12-20v4c0 3 3 5 3 10l-1 6M9 14h6m-5-2v4m4-4v4",
  "Eye care": "M2 12Q12-3 22 12Q12 27 2 12Z M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  Orthopaedics: "M8 4a3 3 0 1 0-4 4 3 3 0 1 0 5 3l4 4a3 3 0 1 0 3 5 3 3 0 1 0 4-4 3 3 0 1 0-5-3l-4-4a3 3 0 1 0-3-5Z",
  Urology: "M9 5C3 0-1 17 6 17c4 0 1-6 4-7Q12 8 9 5ZM15 5c6-5 10 12 3 12-4 0-1-6-4-7q-2-2 1-5ZM8 12q3 0 3 9m5-9q-3 0-3 9",
  Proctology: "M5 18V6Q5 3 8 3h8q3 0 3 3v10q0 3-3 3h-4v3M9 8h5q2 0 2 2t-2 2h-4q-2 0-2 2t2 2h3",
  "Women's health": "M18 9a6 6 0 1 1-12 0 6 6 0 1 1 12 0ZM12 15v7m-4-3h8",
  "Ear, nose & throat": "M5 9a7 7 0 1 1 12 5l-3 5a4 4 0 0 1-7-1M9 9a3 3 0 1 1 5 2q-3 1-3 4",
  "Dental care": "M12 5C3 0 1 7 5 14l2 7q2 2 3-4t4 0q1 6 3 4l2-7C23 7 21 0 12 5Z",
  "Vascular surgery": "M3 11C-1 2 9 1 12 7c3-6 13-5 9 4L12 21ZM2 12h6l2-3 3 6 2-3h7",
};

export function Surgeries({ phone, onlineRequests }: { phone?: string; onlineRequests: boolean }) {
  const { value, error } = useResource<Options>(endpoint);
  const [group, setGroup] = useState("");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [procedure, setProcedure] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [receipt, setReceipt] = useState<number>();
  const form = useRef<HTMLDivElement>(null);
  const groups = Object.entries(value?.groups || {});
  const matches = groups.flatMap(([category, names]) => names.map((name, index) => ({ category, name, index })))
    .filter(item => (!group || item.category === group) &&
      (item.name + " " + item.category).toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a, b) => a.index - b.index);
  function select(name: string) {
    setProcedure(name);
    setFailure("");
    setReceipt(undefined);
    requestAnimationFrame(() => {
      form.current?.scrollIntoView({ block: "center" });
      form.current?.querySelector("input")?.focus({ preventScroll: true });
    });
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || !onlineRequests) return;
    const data = new FormData(e.currentTarget);
    setBusy(true);
    setFailure("");
    try {
      const result = await post<{ id: number }>(endpoint, data);
      setReceipt(result.id);
      form.current?.scrollIntoView({ block: "center" });
    } catch (err) { setFailure((err as Error).message); }
    finally { setBusy(false); }
  }
  return <main className="hs-wrap surgery-page" id="website-care">
    <a href="#portal-services">← Back to services</a>
    <section className="surgery-hero">
      <div className="surgery-intro">
        <b><Icon name="doctor" /> Surgical care</b>
        <h1 id="service-title" tabIndex={-1}>Plan your surgery<br />with confidence</h1>
        <p>Explore procedures, ask about costs or request a second opinion.</p>
        <button onClick={() => document.getElementById("surgery-options")?.scrollIntoView()}>Browse procedures ↓</button>
        <div className="care-photo" aria-hidden="true" />
      </div>
      <div className="surgery-form" ref={form}>
        {error || !onlineRequests ? <p role="status">Online callbacks are currently unavailable. <a href="#portal-contact">Hospital contact details</a></p> :
          !value ? <p role="status">Loading procedures…</p> : receipt ? <div role="status">
            <h2>Callback requested</h2>
            <p>Reference #{receipt} · {procedure || value.unsure}</p>
            <p>Reception will call to discuss your request and confirm the next steps. No surgery has been booked.</p>
            <button className="hs-btn" onClick={() => select("")}>New enquiry</button>
          </div> : <form onSubmit={submit}>
            <h2>Request a callback</h2>
            <label>Full name<input name="name" required maxLength={150} autoComplete="name" placeholder="Enter your name" /></label>
            <div className="surgery-pair">
              <label>Mobile number<input type="tel" name="phone" autoComplete="tel-national" required pattern="[0-9]{10}" maxLength={10} placeholder="10-digit number" /></label>
              <label>City (optional)<input name="city" maxLength={80} autoComplete="address-level2" placeholder="Your city" /></label>
            </div>
            <label>Procedure<select name="procedure" value={procedure || value.unsure} onChange={e => setProcedure(e.target.value)}>
              <option>{value.unsure}</option>
              {groups.map(([title, names]) => <optgroup key={title} label={title}>{names.map(n => <option key={n}>{n}</option>)}</optgroup>)}
            </select></label>
            <label>What can we help with?<select name="reason">{value.reasons.map(r => <option key={r}>{r}</option>)}</select></label>
            {failure && <p role="alert">{failure}</p>}
            <button className="hs-btn" disabled={busy}>{busy ? "Sending…" : "Request a callback"}</button>
            <small>By submitting, you agree to a call about this enquiry.</small>
          </form>}
      </div>
    </section>
    <section id="surgery-options">
      <div className="surgery-heading">
        <h2>Explore procedures</h2>
        <input type="search" aria-label="Search procedures" placeholder="Search surgery or specialty" value={search}
          onChange={e => { setSearch(e.target.value); setExpanded(false); }} />
      </div>
      <p>Choose a procedure to ask reception about availability at this facility.</p>
      <div className="surgery-filters" aria-label="Filter by specialty" role="group">
        {["", ...Object.keys(value?.groups || {})].map(g => <button key={g} aria-pressed={group === g}
          onClick={() => { setGroup(g); setSearch(""); setExpanded(false); }}>{g || "All specialties"}</button>)}
      </div>
      <div className="surgery-grid">
        {matches.slice(0, expanded ? matches.length : 12).map(({ category, name }) =>
          <button key={name} disabled={busy} onClick={() => select(name)} aria-pressed={name === procedure}>
            <span>{drawings[category] ? <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d={drawings[category]} /></svg> : <Icon name="sparkle" />}</span>
            <div><small>{category}</small><strong>{name}</strong></div>
            <span aria-hidden="true">→</span>
          </button>)}
      </div>
      {value && !matches.length && <p role="status">No match. Try a different search or <button onClick={() => select("")}>ask reception</button>.</p>}
      {matches.length > 12 && <button className="surgery-more" onClick={() => setExpanded(!expanded)}>
        {expanded ? "Show fewer procedures" : "View all " + matches.length + " procedures"}</button>}
    </section>
    <section>
      <h2>What happens next?</h2>
      <ol className="surgery-steps">
        <li><b>Share your request</b><p>Select a procedure or choose “Other or not sure” and leave a contact number.</p></li>
        <li><b>Discuss your options</b><p>Ask reception about surgeon availability, consultation fees and insurance paperwork.</p></li>
        <li><b>Plan a consultation</b><p>Confirm the appointment time and what to bring before visiting the hospital.</p></li>
      </ol>
    </section>
    <section>
      <h2>Common questions</h2>
      <details><summary>Can I get a cost estimate?</summary><p>Choose Cost estimate in the callback form. Ask for an itemised estimate including hospital fees and any exclusions.</p></details>
      <details><summary>Can I use my insurance?</summary><p>Choose Insurance enquiry to check hospital arrangements. Your insurer confirms coverage and approval.</p></details>
      <details><summary>Can I ask for a second opinion?</summary><p>Yes. Select Second opinion and ask which records to bring to the consultation.</p></details>
      <details><summary>Does this confirm surgery?</summary><p>No. This form requests a phone call only. There is no online payment or surgery booking.</p></details>
      {phone && <p><a href={"tel:" + phone}>Call reception · {phone}</a></p>}
    </section>
  </main>;
}
