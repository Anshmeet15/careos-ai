import { useEffect, useState, type FormEvent } from "react";
import { Icon } from "./icons";
import { ClinicFlow, type ClinicPage } from "./workflow";
import { Laboratory } from "./laboratory";
import { Pharmacy } from "./pharmacy";
import { Inventory } from "./inventory";
import { Inpatient } from "./inpatient";
import { Insurance } from "./insurance";
import { Reports } from "./reports";

type Session = { username: string | null; csrfToken: string };
type Facility = { id: number; name: string; organizationId: number; organization: string };
type Workspace = { roles: string[]; departments: { id: number; name: string }[] };
type Event = { action: string; subject_id: number; actor_id: number | null; created_at: string };

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch("/api/v1/" + path, { cache: "no-store", ...options });
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    const message = response.status === 403 ? "Access denied or session expired. Reload and sign in again." : "The server request failed.";
    const fields = data && typeof data === "object" ? Object.entries(data)
      .filter(([field]) => field !== "detail").map(([field, value]) => `${field.replaceAll("_", " ")}: ${String(value)}`).join(" ") : "";
    throw new Error(data?.detail || fields || message);
  }
  return data as T;
}

export async function post<T>(path: string, values: object | FormData): Promise<T> {
  const session = await request<Session>("auth/session/");
  const headers: Record<string, string> = { "X-CSRFToken": session.csrfToken };
  if (!(values instanceof FormData)) headers["Content-Type"] = "application/json";
  return request<T>(path, {
    method: "POST", headers,
    body: values instanceof FormData ? values : JSON.stringify(values),
  });
}

async function auth(path: string, values: object = {}): Promise<Session> {
  const session = await request<Session>("auth/session/");
  return request<Session>("auth/" + path + "/", {
    method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": session.csrfToken },
    body: JSON.stringify(values),
  });
}

type Load<T> = { value?: T; error?: string };
export function useResource<T>(path: string | null, revision = 0): Load<T> {
  const [result, setResult] = useState<Load<T> & { path: string | null }>({ path: null });
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal }).then(
      (value) => { if (!controller.signal.aborted) setResult({ path, value }); },
      (error: Error) => { if (!controller.signal.aborted) setResult({ path, error: error.message }); },
    );
    return () => controller.abort();
  }, [path, revision]);
  return result.path === path ? result : {};
}

function Brand() {
  return <div className="brand"><span className="brand-mark" aria-hidden="true" /><span>CareOS <em>AI</em></span></div>;
}

export function LiveApp() {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, retry] = useState(0);
  const health = useResource<{ status: string }>("health/");
  const readiness = useResource<{ database: string }>("ready/");
  const status = health.error ? "Backend unavailable" : readiness.error ? "Database unavailable"
    : health.value && readiness.value ? "Local system ready" : "Checking local system";

  useEffect(() => {
    const controller = new AbortController();
    request<Session>("auth/session/", { signal: controller.signal }).then(
      (value) => { if (!controller.signal.aborted) setSession(value); },
      (failure: Error) => { if (!controller.signal.aborted) setError(failure.message); },
    );
    return () => controller.abort();
  }, [attempt]);

  async function submit(path: string, values?: object) {
    setBusy(true);
    setError("");
    try {
      setSession(await auth(path, values));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }

  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void submit("login", { username: data.get("username"), password: data.get("password") });
  }

  if (session?.username) return <FacilityDashboard username={session.username} status={status} error={error}
    signOut={() => void submit("logout")} busy={busy} />;

  return <div className="login-page">
    <header><Brand /></header>
    <main className="login-main">
      <section className="panel login-panel">
        <h1>Staff sign-in</h1>
        <p role="status">{status}</p>
        {error && <p className="live-error" role="alert">{error}</p>}
        {!session ? (error
          ? <button className="action" onClick={() => { setError(""); retry(attempt + 1); }}>Try again</button>
          : <p>Checking session…</p>)
          : <form onSubmit={signIn}>
            <label>Username<input name="username" autoComplete="username" required maxLength={150} /></label>
            <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={1024} /></label>
            <button type="submit" className="action primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
          </form>}
        <a href="?preview=1">Open synthetic dashboard preview</a>
      </section>
    </main>
  </div>;
}

function FacilityDashboard({ username, status, error, signOut, busy }: {
  username: string; status: string; error: string; signOut: () => void; busy: boolean;
}) {
  const facilities = useResource<Facility[]>("facilities/");
  const [selected, setSelected] = useState<number>();
  const [navigation, navigate] = useState<{ page: ClinicPage; intent?: string }>({ page: "dashboard" });
  const [revision, refresh] = useState(0);
  const [dirty, setDirty] = useState(false);
  function leave() {
    if (dirty && !window.confirm("Discard the unsaved encounter draft?")) return false;
    setDirty(false);
    return true;
  }
  function open(page: ClinicPage, intent?: string) {
    if (page === navigation.page && intent === navigation.intent) return;
    if (leave()) navigate({ page, intent });
  }
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  const facility = facilities.value?.find(({ id }) => selected === id) ?? facilities.value?.[0];
  const scope = facility && `organizations/${facility.organizationId}/facilities/${facility.id}/`;
  const workspace = useResource<Workspace>(scope ? scope + "workspace/" : null, revision);
  const isAdmin = workspace.value?.roles.includes("admin");
  const audit = useResource<Event[]>(scope && isAdmin && navigation.page === "audit" ? scope + "audit/" : null, revision);
  const date = new Date();
  const dateLabel = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" }).format(date);
  const problems = [error, facilities.error, workspace.error, audit.error].filter(Boolean);
  const roleNames: Record<string, string> = {
    admin: "Facility administrator", reception: "Reception", doctor: "Doctor",
    clinician_reviewer: "Clinician reviewer", billing: "Billing", lab_tech: "Lab technician", pharmacy: "Pharmacy",
    inventory: "Inventory",
    inpatient: "Inpatient desk",
    insurance: "Insurance desk",
  };
  const roles = workspace.value?.roles ?? [];
  const links = [
    ["dashboard", "Dashboard", "home", true],
    ["patients", "Patients", "people", roles.includes("reception")],
    ["appointments", "Appointments", "calendar", roles.includes("reception")],
    ["queue", "OPD Queue", "people", roles.some((role) => ["reception", "doctor", "clinician_reviewer"].includes(role))],
    ["doctor", "Doctor Desk", "doctor", roles.includes("doctor")],
    ["review", "Note Review", "file", roles.includes("clinician_reviewer")],
    ["billing", "Billing", "billing", roles.includes("billing")],
    ["laboratory", "Laboratory", "lab", roles.some((role) => ["doctor", "clinician_reviewer", "lab_tech"].includes(role))],
    ["pharmacy", "Pharmacy", "pill", roles.includes("pharmacy")],
    ["inventory", "Inventory", "box", isAdmin || roles.includes("inventory")],
    ["inpatient", "Beds & IPD", "bed", isAdmin || roles.includes("inpatient")],
    ["insurance", "Insurance", "file", isAdmin || roles.includes("insurance")],
    ["reports", "Reports", "bars", isAdmin],
    ["documents", "Documents", "file", roles.some((role) => ["reception", "doctor", "clinician_reviewer"].includes(role))],
    ["setup", "Facility Setup", "box", isAdmin],
    ["audit", "Audit History", "file", isAdmin],
  ] as const;
  const page = links.some(([id, , , allowed]) => id === navigation.page && allowed) ? navigation.page : "dashboard";
  return <div className="shell">
    <aside className="sidebar"><Brand /><nav aria-label="Hospital modules">
      {links.filter(([, , , allowed]) => allowed).map(([id, label, icon]) =>
        <button key={id} type="button" className={page === id ? "nav-item current" : "nav-item"}
          aria-current={page === id ? "page" : undefined} onClick={() => open(id)}><Icon name={icon} />{label}</button>)}
    </nav></aside>
    <div className="workspace">
      <header className="topbar live-topbar">
        {facility && <label className="facility-control">Facility
          <select value={facility.id} onChange={(event) => {
            if (!leave()) return;
            setSelected(Number(event.target.value));
            navigate({ page: "dashboard" });
          }}>
            {facilities.value?.map((option) => <option key={option.id} value={option.id}>
              {option.organization} / {option.name}
            </option>)}
          </select>
        </label>}
        <span className={status === "Local system ready" ? "preview-label" : "live-status"} role="status">{status}</span>
        <span className="live-account">{username}</span>
        <button className="account" onClick={() => { if (leave()) signOut(); }} disabled={busy}><span><Icon name="person" /></span> Sign out</button>
      </header>
      <main id="dashboard">
        <div className="heading"><h1>{page === "dashboard" ? "Hospital Dashboard" : links.find(([id]) => id === page)?.[1]}</h1><time><Icon name="calendar" />{dateLabel}</time></div>
        {problems.map((message, index) => <p key={index} className="live-error" role="alert">{message}</p>)}
        {!facilities.value && !facilities.error && <p role="status">Loading assigned facilities…</p>}
        {facilities.value?.length === 0 && <p role="status">No facility is assigned to this account.</p>}
        {facility && page === "dashboard" && isAdmin && !roles.includes("reception") && <div className="overview">
          <section className="panel live-panel">
            <h2>{facility.name}</h2>
            {workspace.value ? <>
              <h3>Departments</h3>
              {workspace.value.departments.length ? <ul>{workspace.value.departments.map(({ id, name }) =>
                <li key={id}>{name}</li>)}</ul> : <p>No departments configured.</p>}
            </> : !workspace.error && <p role="status">Loading facility details…</p>}
          </section>
          <section className="panel live-panel">
            <h2>Your roles</h2>
            {workspace.value && <ul>{workspace.value.roles.map((role) => <li key={role}>{roleNames[role] ?? role}</li>)}</ul>}
          </section>
        </div>}
        {scope && workspace.value && page === "laboratory" && <Laboratory key={scope} scope={scope} username={username} roles={roles} />}
        {scope && workspace.value && page === "pharmacy" && <Pharmacy key={scope} scope={scope} />}
        {scope && workspace.value && page === "inventory" && <Inventory key={scope} scope={scope} departments={workspace.value.departments} />}
        {scope && workspace.value && page === "inpatient" && <Inpatient key={scope} scope={scope} />}
        {scope && workspace.value && page === "insurance" && <Insurance key={scope} scope={scope} />}
        {scope && workspace.value && page === "reports" && <Reports key={scope} scope={scope} />}
        {scope && workspace.value && !["audit", "laboratory", "pharmacy", "inventory", "inpatient", "insurance", "reports"].includes(page) && <ClinicFlow key={scope + page + (navigation.intent ?? "")}
          scope={scope} page={page} intent={navigation.intent} roles={roles} departments={workspace.value.departments}
          open={open} revision={revision} refresh={() => refresh((value) => value + 1)} leave={leave} setDirty={setDirty} />}
        {isAdmin && page === "audit" && <section id="audit" className="panel queue live-panel">
          <h2>Recent Audit Activity</h2>
          {!audit.value && !audit.error && <p role="status">Loading audit events…</p>}
          {audit.value?.length === 0 && <p role="status">No recent audit events.</p>}
          {!!audit.value?.length && <table>
            <thead><tr>{["Event", "Record", "Actor", "Date"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
            <tbody>{audit.value.map((event, index) => <tr key={index}>
              <td>{event.action}</td><td>{event.subject_id}</td><td>{event.actor_id ?? "System"}</td>
              <td>{new Date(event.created_at).toLocaleString()}</td>
            </tr>)}</tbody>
          </table>}
        </section>}
      </main>
    </div>
  </div>;
}
