import { PatientService, serviceFor, serviceHash as go } from "./patientPortal";
import { AccessDialog, type AccessMode } from "./accessDialog";
import { useEffect, useState, type CSSProperties } from "react";
import { Icon, type IconName } from "./icons";
import { auth, post, useResource, type Session } from "./live";
import { brand } from "./hospitalConfig";
import team from "./team.webp";
import building from "./hospital-exterior.webp";
import "./hospital.css";

export function isPortalSection(hash: string) {
  return hash === login || hash.startsWith("#portal-") || hash === "#patient-login";
}

type Department = { id: number; name: string };
type Hospital = {
  branch: string;
  departments: Department[];
  profile: {
    name?: string;
    description?: string;
    address?: string;
    reception_phone?: string;
    emergency_phone?: string;
    opd_hours?: string;
  };
};
const signup = "#portal-register",
  login = "#user-login",
  staff = "/?crm=1&launch=1";
const services: [string, string, IconName, string][] = [
  ["Book Appointment", "Choose a doctor and visit time", "calendar", "appointments"],
  ["View Lab Reports", "Open released reports", "lab", "my-reports"],
  ["Track OPD Queue", "See your position after check-in", "people", "my-queue"],
  ["View Prescriptions", "Check medicines from signed visits", "pill", "my-medicines"],
  ["Medical History", "Review completed visits", "file", "visit-history"],
  ["Bills and Receipts", "Check payments and invoices", "billing", "bills"],
  ["Patient Feedback", "Share feedback on a completed visit", "sparkle", "feedback"],
  ["BMI Calculator", "Calculate BMI on this device", "bars", "bmi"],
  ["Hospital Contacts", "Reception and OPD information", "person", "contacts"],
];
const book = go("appointments");
const nav = [
  ["Home", "#portal-top"],
  ["Our Doctors", "#portal-doctors"],
  ["Services", "#portal-services"],
  ["Departments", "#portal-departments"],
  ["Book Appointment", book],
  ["About Us", "#portal-about"],
  ["Contact Us", "#portal-contact"],
];

function identity(name: string) {
  return (
    <a className="hs-brand" href="#portal-top">
      {brand.logo ? (
        <img src={brand.logo} alt="" />
      ) : (
        <svg viewBox="0 0 40 40" aria-hidden="true">
          <rect width="40" height="40" rx="12" fill="var(--blue)" />
          <path d="M20 9v22M9 20h22" stroke="white" strokeWidth="7" strokeLinecap="round" />
          <circle cx="35" cy="35" r="5" stroke="var(--navy)" strokeWidth="2" fill="var(--aqua)" />
        </svg>
      )}
      <span>
        {brand.name || name !== "CareOS" ? (
          name
        ) : (
          <>
            <b>Care</b>OS
          </>
        )}
        <em>.</em>
      </span>
    </a>
  );
}

function Header({ name, signed, logout }: { name: string; signed: boolean; logout: () => void }) {
  const [open, set] = useState("");
  const toggle = (key: string) => set(open === key ? "" : key);
  return (
    <header
      onKeyDown={(e) => {
        if (e.key === "Escape") set("");
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) set("");
      }}
      onClick={(e) => {
        if ((e.target as Element).closest("a")) set("");
      }}
    >
      <div className="hs-wrap hs-bar">
        {identity(name)}
        <nav aria-label="Main" className={open === "nav" ? "expanded" : ""}>
          {nav.map(([text, url]) => (
            <a href={url} key={url}>
              {text}
            </a>
          ))}
          <a className="hs-small" href={staff}>
            Admin Portal
          </a>
        </nav>
        <div className="hs-account">
          {signed ? (
            <button className="hs-btn" onClick={logout}>
              Sign out
            </button>
          ) : (
            <a className="hs-btn" href={login}>
              User Login
            </a>
          )}
        </div>
        <a className="hs-staff" href={staff}>
          Admin Portal
        </a>
        <button
          className="hs-small hs-menu"
          aria-label="Menu"
          aria-expanded={open === "nav"}
          onClick={() => toggle("nav")}
        >
          ☰
        </button>
      </div>
    </header>
  );
}

function Search({
  branch,
  departments,
  choose,
}: {
  branch: string;
  departments: Department[];
  choose: (id: number) => void;
}) {
  const [query, setQuery] = useState("");
  const [show, setShow] = useState(false);
  const matches = (name: string) => name.toLowerCase().includes(query.trim().toLowerCase());
  const list = departments.filter((d) => matches(d.name));
  const links = services.filter(([title, desc]) => matches(title + " " + desc));
  return (
    <div
      className="hs-discovery"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setShow(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") setShow(false);
      }}
    >
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          setShow(true);
        }}
      >
        <span title={branch}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M12 22S4 14 4 9a8 8 0 0 1 16 0q0 5-8 13Z" />
            <circle cx="12" cy="9" r="3" />
          </svg>
          <b>{branch}</b>
        </span>
        <input
          type="search"
          aria-label="Search departments and services"
          placeholder="Department or service"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setShow(true);
          }}
          onFocus={() => setShow(true)}
        />
        <button className="hs-btn">
          <Icon name="search" />
          Search
        </button>
      </form>
      {show && (
        <div className="hs-pop" aria-label="Search results">
          {!list.length && !links.length && <p role="status">No results. Try a department name or “reports”.</p>}
          {list.map((d) => (
            <button
              key={d.id}
              onClick={() => {
                setShow(false);
                choose(d.id);
              }}
            >
              {d.name} · Find doctors
            </button>
          ))}
          {links.map(([name, , , id]) => (
            <a key={id} href={go(id)} onClick={() => setShow(false)}>
              {name}
            </a>
          ))}
        </div>
      )}
      <div className="hs-popular">
        Popular searches
        {departments.slice(0, 3).map((d) => (
          <button
            key={d.id}
            onClick={() => {
              setShow(false);
              choose(d.id);
            }}
          >
            {d.name}
          </button>
        ))}
        <a href={go("my-reports")}>Lab reports</a>
        <a href={go("my-queue")}>OPD queue</a>
      </div>
    </div>
  );
}

function Departments({ list, choose }: { list: Department[]; choose: (id: number) => void }) {
  const [all, setAll] = useState(false);
  return (
    <section id="portal-departments" className="hs-wrap hs-section">
      <h2>Find the Right Care for You</h2>
      {!list.length && <p>Department listings are currently unavailable.</p>}
      <div className="hs-grid">
        {list.slice(0, all ? undefined : 4).map((d) => {
          const info = brand.departments[d.name];
          return (
            <article className="hs-card" key={d.id}>
              <img className="hs-round" loading="lazy" src={info?.image || building} alt="" />
              <h3>{d.name}</h3>
              <p>{info?.description || "Find care in " + d.name + "."}</p>
              <details>
                <summary>Explore More</summary>
                <p>{info?.more || "Sign in to explore doctor profiles and choose your visit time."}</p>
              </details>
              <button className="hs-btn" onClick={() => choose(d.id)}>
                Book Appointment
              </button>
            </article>
          );
        })}
      </div>
      {list.length > 4 && (
        <button className="hs-btn" onClick={() => setAll(!all)}>
          {all ? "Show fewer" : "View All Departments"}
        </button>
      )}
    </section>
  );
}

function Stories() {
  const [index, setIndex] = useState(0);
  const reviews = brand.testimonials,
    item = reviews[index];
  return (
    <>
      {!!brand.facilities.length && (
        <section className="hs-wrap hs-section">
          <h2>Hospital facilities</h2>
          <div className="hs-grid">
            {brand.facilities.map((f) => (
              <article key={f.name} className="hs-card">
                <img src={f.image} loading="lazy" alt="" />
                <h3>{f.name}</h3>
                <p>{f.description}</p>
                <a href={f.action.href}>{f.action.label} →</a>
              </article>
            ))}
          </div>
        </section>
      )}
      {item && (
        <section className="hs-wrap hs-section">
          <h2>Patient stories</h2>
          <blockquote aria-live="polite">
            {item.quote}
            <p>
              {item.displayName} · {item.department} · {item.date} {item.rating && "★ " + item.rating}
            </p>
          </blockquote>
          {reviews.length > 1 && (
            <div className="hs-row">
              {[-1, 1].map((delta) => (
                <button
                  className="hs-btn"
                  key={delta}
                  onClick={() => setIndex((index + delta + reviews.length) % reviews.length)}
                >
                  {delta < 0 ? "Previous" : "Next"}
                </button>
              ))}
            </div>
          )}
        </section>
      )}
      {!!brand.articles.length && (
        <section className="hs-wrap hs-section">
          <h2>Health articles</h2>
          <div className="hs-grid">
            {brand.articles.map((a) => (
              <article key={a.href} className="hs-card">
                <img src={a.image} loading="lazy" alt="" />
                <small>{a.category}</small>
                <h3>{a.title}</h3>
                <p>
                  {a.author} · {a.date}
                </p>
                <a href={a.href}>Read More →</a>
              </article>
            ))}
          </div>
        </section>
      )}
    </>
  );
}

function Contact({ profile: p }: { profile: Hospital["profile"] }) {
  return (
    <>
      {p.address && <span>{p.address}</span>}
      {p.reception_phone && <a href={"tel:" + p.reception_phone}>Reception · {p.reception_phone}</a>}
      {p.emergency_phone && <a href={"tel:" + p.emergency_phone}>Emergency · {p.emergency_phone}</a>}
      {p.opd_hours && <span>OPD · {p.opd_hours}</span>}
    </>
  );
}

export function HospitalLanding({ initial }: { initial?: AccessMode } = {}) {
  const [hash, setHash] = useState(location.hash);
  const [adminLogin, setAdminLogin] = useState(initial === "staff");
  const [revision, refresh] = useState(0);
  const session = useResource<Session>("auth/session/", revision);
  const signed = !!session.value?.patientPortal;
  const info = useResource<Hospital>("hospital/");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const service = serviceFor(hash);
  const userLogin = hash === signup || hash === login || hash === "#portal-login" || hash === "#patient-login";
  const dialog = adminLogin
    ? "staff"
    : !signed && (session.value || session.error) && (service || userLogin)
      ? hash === signup
        ? "signup"
        : "patient"
      : null;
  const [selection, setSelection] = useState(0);

  function replaceHash(value: string) {
    history.replaceState(null, "", "/" + value);
    setHash(value);
  }

  useEffect(() => {
    const change = () => setHash(location.hash);
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);

  useEffect(() => {
    if (signed && userLogin) {
      replaceHash("#portal-services");
      return;
    }
    const id = signed && service ? "website-care" : hash.slice(1);
    if (id && !dialog) {
      document.getElementById(id)?.scrollIntoView({ block: "start" });
      if (service && signed) document.getElementById("service-title")?.focus({ preventScroll: true });
    }
  }, [hash, signed, service, dialog, selection, userLogin]);

  async function logout() {
    try {
      await auth("logout");
      replaceHash("");
      location.reload();
    } catch {
      setError("Sign out failed. Please try again.");
    }
  }
  const p = info.value?.profile || {};
  const name = brand.name || p.name || "CareOS";
  const departments = info.value?.departments || [];
  const contact = p.address || p.emergency_phone || p.opd_hours || p.reception_phone;
  useEffect(() => {
    document.title = name + " | Appointments & patient services";
  }, [name]);
  async function choose(id: number) {
    if (pending) return;
    setPending(true);
    try {
      await post("hospital/", { department: id });
      setPending(false);
      setSelection((value) => value + 1);
      location.hash = go("find-care");
    } catch {
      setPending(false);
      setError("Unable to select a department. Please retry.");
    }
  }
  const faqs = [...brand.faqs];
  if (p.opd_hours) faqs.push(["What are the OPD timings?", p.opd_hours]);
  if (p.reception_phone) faqs.push(["How can I contact reception?", "Call " + p.reception_phone + "."]);
  return (
    <>
      {dialog && (
        <AccessDialog
          initial={dialog}
          name={name}
          close={() => {
            if (initial) location.replace("/");
            else if (adminLogin) setAdminLogin(false);
            else replaceHash(service ? "#portal-services" : "");
          }}
          complete={(admin) => {
            if (admin || initial) {
              history.replaceState(null, "", admin ? "/?crm=1" : "/#portal-services");
              location.reload();
              return;
            }
            setAdminLogin(false);
            if (!service) replaceHash("#portal-services");
            refresh((value) => value + 1);
          }}
        />
      )}
      <div
        onClick={(event) => {
          if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
          const link = (event.target as Element).closest("a")?.getAttribute("href");
          if (link === staff) {
            event.preventDefault();
            setAdminLogin(true);
          } else if (link === hash && service) {
            document.getElementById("website-care")?.scrollIntoView();
          }
        }}
        className="hs"
        id="portal-top"
        style={{ "--blue": brand.primary, "--aqua": brand.accent } as CSSProperties}
      >
        {contact && (
          <div className="hs-info">
            <div className="hs-wrap hs-row">
              <Contact profile={p} />
            </div>
          </div>
        )}
        <Header name={name} signed={signed} logout={logout} />
        <main>
          <section className="hs-hero">
            <div className="hs-scene">
              <img src={brand.banner || building} alt="" fetchPriority="high" />
            </div>
            {!brand.banner && <small>Illustrative image</small>}
            <div className="hs-wrap">
              <div className="hs-copy">
                <h1>
                  Your health, <em>our priority.</em>
                </h1>
                <p>Find the right specialist, book appointments and manage your care in one place.</p>
                <div className="hs-row">
                  <a className="hs-btn" href={book}>
                    <Icon name="calendar" />
                    Book an Appointment
                  </a>
                  <a className="hs-btn hs-outline" href="#portal-departments">
                    Explore Departments
                  </a>
                </div>
                <Search branch={info.value?.branch || name} departments={departments} choose={choose} />
              </div>
            </div>
          </section>
          <section className="hs-wrap hs-section hs-doctor-intro" id="portal-doctors">
            <h2>Our Doctors</h2>
            <div className="care-cards">
              {[
                ["Instant Video Consultation", "Unavailable online · Book a clinic visit", book],
                ["Find Doctors Near You", "Browse hospital doctors", go("our-doctors")],
                ["Lab Tests", "View your test reports", go("my-reports")],
                ["Surgeries", "Ask reception about availability", p.reception_phone ? "#portal-contact" : go("contacts")],
              ].map(([title, description, href]) => (
                <a key={title} href={href}>
                  <span className="care-photo" aria-hidden="true" />
                  <h3>{title}</h3>
                  <p>{description}</p>
                </a>
              ))}
            </div>
          </section>
          {signed && service && (
            <div id="website-care">
              <PatientService key={selection} hash={hash} />
            </div>
          )}
          {pending && (
            <p className="hs-error" role="status">
              Finding doctors…
            </p>
          )}
          {error && (
            <p role="alert" className="hs-error">
              {error} <button onClick={() => setError("")}>Dismiss</button>
            </p>
          )}
          <section className="hs-wrap hs-section" id="portal-services">
            <h2>
              Services
            </h2>
            <p className="service-intro">
              {signed ? "You’re signed in. Choose a service below." : "Choose a service and log in to continue."}
            </p>
            <div className="hs-grid">
              {services.map(([title, desc, icon, id]) => (
                <a className="hs-card" href={go(id)} key={id}>
                  <i>
                    <Icon name={icon} />
                  </i>
                  <h3>{title}</h3>
                  <p>{desc}</p>
                  <strong>{service?.id === id && signed ? "View again ↑" : "Open →"}</strong>
                </a>
              ))}
            </div>
          </section>
          <div className="hs-tint">
            {info.value ? (
              <Departments list={departments} choose={choose} />
            ) : (
              <section className="hs-wrap hs-section" id="portal-departments">
                <h2>Departments</h2>
                <p role="status">
                  {info.error
                    ? "Department listings are unavailable. Please try again later."
                    : "Loading departments…"}
                </p>
              </section>
            )}
          </div>
          <section className="hs-wrap hs-section hs-split" id="portal-about">
            <figure>
              <img
                src={brand.building || team}
                loading="lazy"
                alt={brand.building ? "Hospital exterior" : "Illustrative healthcare team"}
              />
              {!brand.building && <figcaption>Illustrative healthcare team</figcaption>}
            </figure>
            <div>
              <h2>About {name}</h2>
              <p>
                {brand.introduction ||
                  p.description ||
                  "Our website brings your visits, records and payments together. Plan your visit from home and stay connected to your care team after your appointment."}
              </p>
              {brand.about.map(([label, desc]) => (
                <div key={label}>
                  <h3>{label}</h3>
                  <p>{desc}</p>
                </div>
              ))}
              <h3>Why choose {name}?</h3>
              {[
                "Book appointments online",
                "Track your OPD queue position",
                "Access released reports and digital receipts",
              ].map((t) => (
                <p className="hs-benefit" key={t}>
                  {t}
                </p>
              ))}
              {brand.statistics.map(([label, value]) => (
                <p key={label}>
                  <strong>{value}</strong> {label}
                </p>
              ))}
            </div>
          </section>
          <Stories />
          <section className="hs-tint">
            <div className="hs-wrap hs-section hs-split">
              <div id="portal-faq">
                <h2>Frequently asked questions</h2>
                {faqs.map(([q, a]) => (
                  <details key={q}>
                    <summary>{q}</summary>
                    <p>{a}</p>
                  </details>
                ))}
              </div>
              <aside id="portal-contact">
                <h2>Contact us</h2>
                <h3>{name}</h3>
                <Contact profile={p} />
                {brand.email && <a href={"mailto:" + brand.email}>{brand.email}</a>}
                {brand.visitingHours && <p>Visiting hours · {brand.visitingHours}</p>}
                {brand.mapImage && <img loading="lazy" src={brand.mapImage} alt="Hospital location map" />}
                {brand.directions && <a href={brand.directions}>Get Directions ↗</a>}
                {brand.whatsapp && <a href={brand.whatsapp}>WhatsApp enquiry ↗</a>}
                {!contact && !brand.email && <p>Public contact details are currently unavailable.</p>}
                <a href={go("contacts")}>View hospital contacts →</a>
              </aside>
            </div>
          </section>
        </main>
        <footer>
          <div className="hs-wrap">
            <div className="hs-grid">
              <div>
                {identity(name)}
                <p>Appointments and patient services in one place.</p>
              </div>
              <div>
                <h3>Hospital</h3>
                {nav.slice(1).map(([t, u]) => (
                  <a key={u} href={u}>
                    {t}
                  </a>
                ))}
              </div>
              <div>
                <h3>Patients</h3>
                {signed ? (
                  <a href={book}>My appointments</a>
                ) : (
                  <>
                    <a href={signup}>Registration</a>
                    <a href={login}>User login</a>
                  </>
                )}
                <a href={go("my-reports")}>Reports</a>
                <a href={go("bills")}>Billing</a>
                <a href="#portal-faq">FAQs</a>
              </div>
              <div>
                <h3>Connect</h3>
                <Contact profile={p} />
                <a href="#portal-contact">Contact us</a>
                <a href={staff}>Admin Portal</a>
                {brand.social.map((l) => (
                  <a key={l.href} href={l.href}>
                    {l.label}
                  </a>
                ))}
                {brand.privacy && <a href={brand.privacy}>Privacy Policy</a>}
                {brand.terms && <a href={brand.terms}>Terms and Conditions</a>}
              </div>
            </div>
            <div className="hs-row">
              © {new Date().getFullYear()} {name}
              <span>Powered by CareOS AI</span>
            </div>
          </div>
        </footer>
        <nav aria-label="Mobile shortcuts" className="hs-bottom">
          <a href="#portal-top">
            <Icon name="home" />
            Home
          </a>
          <a href="#portal-doctors">
            <Icon name="doctor" />
            Our Doctors
          </a>
          <a href={book}>
            <Icon name="calendar" />
            Book Appointment
          </a>
          <a href={signed ? "#portal-services" : login}>
            <Icon name="person" />
            {signed ? "Services" : "User Login"}
          </a>
        </nav>
      </div>
    </>
  );
}
