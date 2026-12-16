import { LabReports } from "./patientPortal";
import { useState, type FormEvent } from "react";
import { post, useResource } from "./live";
import { Data } from "./workflow";
import type { ToolsData } from "./patientTools";
import "./labRequests.css";

type Product = { code: string; name: string; category: string; includes: string; home: boolean; price: number };
const modes = { centre: "Centre visit", home: "Home collection", callback: "Request a callback" };
type Mode = keyof typeof modes;
type Booking = {
  id: number; items: Product[]; mode: Mode; status: string; created: string; preferred: string | null; uploaded: boolean;
};
type Catalogue = { catalogue: Product[]; requests?: Booking[]; phone?: string };
const path = "hospital/lab-requests/";
const date = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });
const money = (value: number) => "₹" + value.toLocaleString("en-IN");

function Summary({ row }: { row: Booking }) {
  return <div>
    <b>#{row.id} · {modes[row.mode]} · {row.status}</b>
    <p>{row.items.map(item => item.name).join(", ")}</p>
    <small>{row.preferred ? "Preferred" : "Requested"} · {date.format(new Date(row.preferred || row.created))} IST
      {row.uploaded && " · Prescription attached"}</small>
  </div>;
}

export function LabTests({ facility, contacts, initialMode = "centre" }: {
  facility: string;
  contacts: Partial<ToolsData["contacts"]>;
  initialMode?: "centre" | "home";
}) {
  const [revision, refresh] = useState(0);
  const resource = useResource<Catalogue>(path, revision);
  const [view, setView] = useState<"browse" | "checkout" | "history" | "reports">("browse");
  const [filter, setFilter] = useState("All");
  const [query, search] = useState("");
  const [cart, setCart] = useState<Product[]>([]);
  const [mode, setMode] = useState<Mode>(initialMode);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const total = cart.reduce((sum, item) => sum + item.price, 0);
  const home = cart.every(item => item.home);
  const selected = (item: Product) => cart.some(entry => entry.code === item.code);
  function toggle(item: Product) {
    setCart(selected(item) ? cart.filter(entry => entry.code !== item.code) : [...cart, item]);
    if (!item.home && mode === "home") setMode("centre");
  }
  function checkout(choice: Mode) {
    document.getElementById("website-care")?.scrollIntoView();
    setMode(choice);
    setView("checkout");
    setError("");
    setNotice("");
  }
  async function send(event?: FormEvent<HTMLFormElement>, cancel?: number) {
    event?.preventDefault();
    if (busy) return;
    const data = new FormData(event?.currentTarget);
    if (!cancel) {
      const prescription = data.get("prescription");
      if (prescription instanceof File && prescription.size > 8 * 1024 * 1024) {
        setError("Choose a PNG or JPEG prescription no larger than 8 MiB.");
        return;
      }
      data.set("mode", mode);
      for (const item of cart) data.append("codes", item.code);
      if (mode !== "callback") data.set("preferred", data.get("preferred") + ":00+05:30");
      if (!(data.get("prescription") as File)?.size) data.delete("prescription");
    }
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const row = await post<Booking>(cancel ? path + cancel + "/cancel/" : path, data);
      if (!cancel) setCart([]);
      setNotice(cancel ? "Request cancelled." : `Request #${row.id} sent. Reception will call to confirm.`);
      setView("history");
      refresh(n => n + 1);
    } catch (e) { setError((e as Error).message); }
    finally {
      setBusy(false);
      document.getElementById("website-care")?.scrollIntoView();
    }
  }
  return <Data state={resource}>{({ catalogue, requests = [], phone }) => {
    const terms = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
    const list = catalogue.filter(item => (mode !== "home" || item.home) && (filter === "All" || item.category === filter) &&
      terms.every(term => [item.name, item.code, item.category].join(" ").toLowerCase().includes(term)));
    return <div className="lab-shop">
      <div className="lab-actions">
        <button aria-pressed={view === "browse"} onClick={() => {
          if (mode === "callback") setMode(home ? initialMode : "centre");
          setView("browse"); setError(""); setNotice("");
        }}>Find tests</button>
        <button aria-pressed={view === "history"} onClick={() => { setView("history"); refresh(n => n + 1); setError(""); setNotice(""); }}>My requests</button>
        <button aria-pressed={view === "reports"} onClick={() => {
                setView("reports");
          setError("");
          setNotice("");
        }}>View reports</button>
        <button className="lab-primary" disabled={!cart.length} onClick={() => checkout(mode === "home" ? mode : "centre")}>
          Cart ({cart.length}) · {money(total)}</button>
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
      {view === "reports" ? <LabReports /> : view === "history" ? <>
        {!requests.length && <p>No requests in this browser session.</p>}
        {requests.map(row => <article key={row.id}><Summary row={row} />
          {row.status === "pending" && <button disabled={busy} onClick={() => send(undefined, row.id)}>Cancel request</button>}
        </article>)}
      </> : <>
        <aside>
          <b>{facility}</b>
          <p>{[contacts.address, contacts.opd_hours, contacts.reception_phone].filter(Boolean).join(" · ") || "Request a callback for centre details."}</p>
          {view === "browse" && <button onClick={() => checkout("callback")}>Upload prescription / Request callback</button>}
        </aside>
        {catalogue.length > 0 && <small>Indicative tests and prices · Reception confirms availability, preparation and final charges.</small>}
        {view === "browse" ? <>
          {catalogue.length ? <>
            <div className="lab-actions">
              <button aria-pressed={mode !== "home"} onClick={() => setMode("centre")}>Centre visit</button>
              <button aria-pressed={mode === "home"} disabled={!home} onClick={() => { setMode("home"); setFilter("All"); }}>Home collection</button>
              {!home && <small>Remove imaging tests to choose home collection.</small>}
            </div>
            <div className="lab-search">
              <input type="search" aria-label="Search tests and packages" placeholder="Search tests and packages, e.g. CBC" value={query}
                onChange={e => { search(e.target.value); setFilter("All"); }} />
              {query && <button type="button" onClick={() => { search(""); setFilter("All"); }}>Clear search</button>}
            </div>
            <div className="lab-actions">
              {["All", ...new Set(catalogue.filter(item => mode !== "home" || item.home).map(item => item.category))].map(category =>
                <button key={category} aria-pressed={category === filter} onClick={() => setFilter(category)}>{category}</button>)}
            </div>
            {terms.length > 0 && <p role="status">{list.length} matching {list.length === 1 ? "test" : "tests"}</p>}
            <div className="lab-list">
              {list.map(item => <article key={item.code}>
                <small>{item.category} · {item.home ? "Home or centre" : "Centre only"}</small>
                <h3>{item.name}</h3>
                {item.includes && <p>{item.includes}</p>}
                <div><b>{money(item.price)}</b>
                  <button aria-pressed={selected(item)} onClick={() => toggle(item)}>{selected(item) ? "Remove" : "Add to cart"}</button>
                </div>
              </article>)}
            </div>
            {!list.length && <p>No matching tests. Try another search or request a callback.</p>}
            {!!cart.length && <button className="lab-primary" onClick={() => checkout(mode === "home" ? mode : "centre")}>Review cart · {money(total)}</button>}
          </> : <p>Online prices are unavailable. Request a callback to enquire about tests.</p>}
        </> : <form className="lab-checkout" onSubmit={e => send(e)}>
          <h3>{mode === "callback" ? "Request a lab callback" : "Review your request"}</h3>
          {cart.map(item => <article key={item.code}>{item.name} · {money(item.price)}
            <button type="button" onClick={() => toggle(item)}>Remove</button></article>)}
          {!!cart.length && <b>Estimated total · {money(total)}</b>}
          {mode !== "callback" && <label>Service<select value={mode} onChange={e => setMode(e.target.value as Mode)}>
            <option value="centre">{modes.centre}</option>
            <option value="home" disabled={!home}>{modes.home}</option>
          </select></label>}
          {!home && <small>Imaging requires a centre visit.</small>}
          {mode !== "callback" && <label>Preferred date and time (IST)<input type="datetime-local" name="preferred" required /></label>}
          {mode === "home" && <label>Collection address with PIN code<textarea name="address" maxLength={300} required /></label>}
          <label>Patient name<input name="name" maxLength={150} required /></label>
          <label>Contact number<input name="phone" type="tel" defaultValue={phone} required maxLength={16}
            pattern="[+]?[0-9]{7,15}" title="Enter 7 to 15 digits, optionally starting with +" /></label>
          <label>Prescription (optional, JPEG or PNG up to 8 MiB)<input name="prescription" type="file" accept="image/png,image/jpeg" /></label>
          <p>Reception will review your request. No payment will be taken here.</p>
          <button type="button" disabled={busy} onClick={() => {
            setView("browse"); setError("");
            if (mode === "callback") setMode(home ? initialMode : "centre");
          }}>Back to tests</button>
          <button className="lab-primary" disabled={busy || (!cart.length && mode !== "callback")}>{busy ? "Sending…" : "Send request"}</button>
        </form>}
      </>}
    </div>;
  }}</Data>;
}
