import { useEffect, useState, type FormEvent } from "react";
import { canOpenModule, crmGroups } from "./crmModules";
import { Icon } from "./icons";
import { ClinicFlow, type ClinicPage } from "./workflow";
import { Laboratory } from "./laboratory";
import { Pharmacy } from "./pharmacy";
import { Inventory } from "./inventory";
import { Inpatient } from "./inpatient";
import { Insurance } from "./insurance";
import { HospitalLanding } from "./hospitalLanding";
import { DashboardKpis, Reports } from "./reports";

export type Session = { username: string | null; csrfToken: string; patientPortal: boolean };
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

export async function auth(path: string, values: object = {}): Promise<Session> {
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

export function LiveApp({ launched, requireSignIn }: { launched: boolean; requireSignIn: boolean }) {
  const [session, setSession] = useState<Session>();
  const [signInAllowed, allowSignIn] = useState(launched);
  const [signInRequired, setSignInRequired] = useState(requireSignIn);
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

  async function submit(path: "login" | "logout", values?: object) {
    setBusy(true);
    setError("");
    try {
      const nextSession = await auth(path, values);
      if (path === "login" && nextSession.username) {
        window.history.replaceState(null, "");
        setSignInRequired(false);
      }
      setSession(nextSession);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }

  function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void submit("login", { username: data.get("username"), password: data.get("password"), workspace: "staff" });
  }

  if (session?.username && !session.patientPortal && !signInRequired) return <FacilityDashboard username={session.username} status={status} error={error}
    signOut={() => {
      allowSignIn(true);
      window.history.replaceState(null, "", "?crm=1");
      void submit("logout");
    }} busy={busy} />;

  if (!signInAllowed) return <HospitalLanding />;

  return <div className="login-page">
    <header><Brand /></header>
    <main className="login-main">
      <section className="panel login-panel">
        <h1>Staff sign-in</h1>
        <p role="status">{status}</p>
        {session?.patientPortal && <p>Sign in with your staff account to open CRM tools.</p>}
        {error && <p className="live-error" role="alert">{error}</p>}
        {!session ? (error
          ? <button className="action" onClick={() => { setError(""); retry(attempt + 1); }}>Try again</button>
          : <p>Checking session…</p>)
          : <form onSubmit={signIn}>
            <label>Username<input name="username" autoComplete="username" required maxLength={150} /></label>
            <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={1024} /></label>
            <button type="submit" className="action primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
          </form>}
      </section>
    </main>
  </div>;
}

function locationSelection() {
  const page = window.location.hash.slice(1);
  const equipment = /^equipment-issue-(\d+)-(\d+)$/.exec(page);
  if (equipment) return {page: "equipment" as const, facility: Number(equipment[1]), intent: equipment[2]};
  return {page: (!page || page === "home" ? "dashboard" : page) as ClinicPage, facility: undefined, intent: undefined};
}

function FacilityDashboard({ username, status, error, signOut, busy }: {
  username: string; status: string; error: string; signOut: () => void; busy: boolean;
}) {
  const facilities = useResource<Facility[]>("facilities/");
  const [collapsed, setCollapsed] = useState(() => window.matchMedia("(max-width: 720px)").matches);
  const [selected, setSelected] = useState<number | undefined>(() => locationSelection().facility);
  const [navigation, navigate] = useState<{ page: ClinicPage; intent?: string }>(() => locationSelection());
  const [revision, refresh] = useState(0);
  const [dirty, setDirty] = useState(false);
  function leave() {
    if (dirty && !window.confirm("Discard the unsaved encounter draft?")) return false;
    setDirty(false);
    return true;
  }
  function open(page: ClinicPage, intent?: string) {
    if (page === navigation.page && intent === navigation.intent) return;
    if (leave()) {
      if (page !== locationSelection().page || intent !== locationSelection().intent) window.history.pushState(null, "", `#${page}`);
      navigate({ page, intent });
      window.scrollTo(0, 0);
      if (window.matchMedia("(max-width: 720px)").matches) setCollapsed(true);
    }
  }
  useEffect(() => {
    function followLocation() {
      const selection = locationSelection();
      if (selection.page === navigation.page && selection.intent === navigation.intent && selection.facility === undefined) return;
      if (dirty && !window.confirm("Discard the unsaved encounter draft?")) {
        window.history.pushState(null, "", `#${navigation.page}`);
        return;
      }
      setDirty(false);
      if (selection.facility !== undefined) setSelected(selection.facility);
      navigate(selection);
    }
    window.addEventListener("hashchange", followLocation);
    return () => window.removeEventListener("hashchange", followLocation);
  }, [dirty, navigation.page]);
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
  const dateLabel = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" }).format(date);
  const problems = [error, facilities.error, workspace.error, audit.error].filter(Boolean);
  const roleNames: Record<string, string> = {
    admin: "Facility administrator", reception: "Reception", doctor: "Doctor",
    clinician_reviewer: "Clinician reviewer", billing: "Billing", lab_tech: "Lab technician", pharmacy: "Pharmacy",
    inventory: "Inventory",
    inpatient: "Inpatient desk",
    insurance: "Insurance desk",
  };
  const roles = workspace.value?.roles ?? [];
  const groups = crmGroups.map(({ label, modules }) => ({
    label,
    links: modules.map((module) =>
      [module.page, module.label, module.icon, canOpenModule(module, roles)] as const),
  }));
  const links = groups.flatMap((group) => group.links);
  const operations = groups.find((group) => group.label === "Operations tools")?.links.filter(([, , , allowed]) => allowed) ?? [];
  const page = links.some(([id, , , allowed]) => id === navigation.page && allowed) ? navigation.page : "dashboard";
  return <div className={`shell live-shell${collapsed ? " sidebar-collapsed" : ""}`}>
    <aside className="sidebar">
      <div className="sidebar-header"><Brand />
        <button type="button" className="action sidebar-toggle" aria-controls="module-navigation" aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand hospital modules" : "Collapse hospital modules"} onClick={() => setCollapsed(!collapsed)}>
          <Icon name="menu" /><span className="mobile-tools-label">{collapsed ? "Show tools" : "Hide tools"}</span>
        </button>
      </div>
      <nav id="module-navigation" aria-label="Hospital modules">
        {groups.map((group) => {
          const visible = group.links.filter(([, , , allowed]) => allowed);
          return visible.length > 0 && <div className="nav-group" key={group.label}>
            <p className="nav-heading">{group.label}</p>
            {visible.map(([id, label, icon]) => <button key={id} type="button" className={page === id ? "nav-item current" : "nav-item"}
              aria-current={page === id ? "page" : undefined} title={label} aria-label={label} onClick={() => open(id)}>
              <Icon name={icon} /><span>{label}</span></button>)}
          </div>;
        })}
      </nav>
    </aside>
    <div className="workspace">
      <header className="topbar live-topbar">
        {facility && <label className="facility-control">Facility
          <select value={facility.id} onChange={(event) => {
            if (!leave()) return;
            setSelected(Number(event.target.value));
            window.history.replaceState(null, "", "#dashboard");
            navigate({ page: "dashboard" });
          }}>
            {facilities.value?.map((option) => <option key={option.id} value={option.id}>
              {option.organization} / {option.name}
            </option>)}
          </select>
        </label>}
        <span className={status === "Local system ready" ? "preview-label" : "live-status"} role="status">{status}</span>
        <span className="live-account">{username}</span>
        <button className="account" onClick={() => {
          if (leave()) {
            window.history.replaceState(null, "", window.location.pathname + window.location.search);
            signOut();
          }
        }} disabled={busy}><span><Icon name="person" /></span> Sign out</button>
      </header>
      <main id="workspace-content">
        {(page !== "patients" || navigation.intent?.startsWith("profile-")) &&
          <div className={page === "dashboard" ? "heading crm-dashboard-banner" : "heading"}>
            <h1>{page === "dashboard" ? "Hospital Dashboard" : page === "patients" ? "Patient profile" : links.find(([id]) => id === page)?.[1]}</h1>
            {page === "dashboard" && <time><Icon name="calendar" />{dateLabel}</time>}
          </div>}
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
        {page === "dashboard" && operations.length > 0 && <section className="panel operations-grid-panel" aria-label="Hospital operations tools">
          <h2>Hospital operations tools</h2>
          <div className="workflow-rule-grid">
            {operations.map(([id, label, icon]) => <button className="action" key={id} onClick={() => open(id)}>
              <Icon name={icon} />{label}
            </button>)}
          </div>
        </section>}
        {scope && workspace.value && page === "laboratory" && <Laboratory key={scope} scope={scope} username={username} roles={roles} />}
        {scope && workspace.value && page === "pharmacy" && <Pharmacy key={scope + (navigation.intent ?? "")} scope={scope} visitId={navigation.intent} />}
        {scope && workspace.value && page === "inventory" && <Inventory key={scope} scope={scope} departments={workspace.value.departments} openPurchasing={() => open("purchasing")} />}
        {scope && workspace.value && page === "inpatient" && <Inpatient key={scope + (navigation.intent ?? "")} scope={scope} intent={navigation.intent} openHousekeeping={() => open("housekeeping")} />}
        {scope && workspace.value && page === "insurance" && <Insurance key={scope + (navigation.intent ?? "")} scope={scope} intent={navigation.intent} />}
        {scope && workspace.value && page === "reports" && <Reports key={scope} scope={scope} departments={workspace.value.departments} />}
        {scope && workspace.value && !["audit", "laboratory", "pharmacy", "inventory", "inpatient", "insurance", "reports"].includes(page) && <ClinicFlow key={scope + page + (navigation.intent ?? "")}
          scope={scope} page={page} intent={navigation.intent} roles={roles} departments={workspace.value.departments}
          open={open} revision={revision} refresh={() => refresh((value) => value + 1)} leave={leave} setDirty={setDirty} />}
        {scope && isAdmin && page === "dashboard" && <DashboardKpis key={scope} scope={scope} revision={revision} />}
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
