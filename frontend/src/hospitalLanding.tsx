import { Directory } from "./publicCare";
import { Surgeries } from "./surgeries";
import { VideoConsultation } from "./videoConsultation";
import { LabTests } from "./labRequests";
import { GuestVisit } from "./guestVisit";
import { EmergencyPage } from "./emergency";
import { LabReports, serviceFor, serviceHash as go, type PatientDoctor } from "./patientPortal";
import { AccessDialog, type AccessMode } from "./accessDialog";
import { ContactDialog } from "./contactDialog";
import { useRef, useEffect, useState, type CSSProperties } from "react";
import { Icon, type IconName } from "./icons";
import { post, useResource } from "./live";
import { brand } from "./hospitalConfig";
import walk from "./hospital-walk.mp4";
import team from "./team.webp";
import building from "./hospital-exterior.webp";
import "./hospital.css";
import "./homeHub.css";

function HospitalFilm() {
  const film = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const video = film.current!;
    const preference = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      if (preference.matches) video.pause();
      else void video.play().catch(() => undefined);
    };
    sync();
    preference.addEventListener("change", sync);
    return () => preference.removeEventListener("change", sync);
  }, []);
  return (
    <>
      <img
        className="film-still"
        alt=""
        src={brand.banner || team}
        fetchPriority="high"
      />
      {!failed && <video
        ref={film}
        aria-hidden="true"
        muted
        playsInline
        loop
        preload="none"
        src={walk}
        onError={() => setFailed(true)}
      />}
    </>
  );
}

export function isPortalSection(hash: string) {
  return (
    hash === login || hash.startsWith("#portal-") || hash === "#patient-login"
  );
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
  login = "#user-login";
const book = go("appointments");
const contactFormRoute = "#portal-contact-form";
const emergencyRoute = "#portal-emergency";
const ambulanceRoute = "#portal-emergency-request";
const collectionRoute = "#portal-home-collection";
const shortcuts: [string, string, IconName][] = [
  ["Find a Doctor", go("our-doctors"), "people"],
  ["Medical Reports", go("my-reports"), "file"],
  ["Our Departments", go("our-doctors"), "menu"],
  ["Patient Portal", "/?patient=1&access=existing", "person"],
];
const serviceTiles: [string, string, IconName][] = [
  ["Lab Tests", go("lab-tests"), "lab"],
  ["Home Sample Collection", collectionRoute, "home"],
  ["Video Consultation", go("video-consultation"), "video"],
  ["Surgeries", go("surgeries"), "bed"],
  ["Appointments", book, "calendar"],
  ["Medical Reports", go("my-reports"), "file"],
];
const nav = [
  ["Home", "#portal-top"],
  ["Our Doctors", go("our-doctors")],
  ["Services", "#portal-services"],
  ["Departments", go("our-doctors")],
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
          <path
            d="M20 9v22M9 20h22"
            stroke="white"
            strokeWidth="7"
            strokeLinecap="round"
          />
          <circle
            cx="35"
            cy="35"
            r="5"
            stroke="var(--navy)"
            strokeWidth="2"
            fill="var(--aqua)"
          />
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

function Header({ name }: { name: string }) {
  const [open, set] = useState("");
  const [raised, raise] = useState(false);
  useEffect(() => {
    const update = () => raise(scrollY > 18);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);
  const toggle = (key: string) => set(open === key ? "" : key);
  return (
    <header
      className={raised ? "raised" : ""}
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
        <div className="hs-brand-cluster">
          {identity(name)}
          <a className="hs-btn emergency-entry" href={emergencyRoute}>
            <Icon name="ambulance" />
            <span>Emergency</span>
          </a>
        </div>
        <nav aria-label="Main" className={open === "nav" ? "expanded" : ""}>
          {nav.filter(([text]) => text !== "Departments").map(([text, url]) => (
            <a
              href={url}
              key={url}
              aria-current={
                (location.hash || "#portal-top") === url ? "page" : undefined
              }
            >
              {text}
            </a>
          ))}
        </nav>
        <div className="hs-account">
          <a className="hs-btn quick-link" href={book}>
            <Icon name="calendar" />
            Book Appointment
          </a>
          <a
            className="hs-btn hs-patient-login"
            href="/?patient=1&access=existing"
          >
            <Icon name="person" />
            Patient Login
          </a>
          <a className="hs-btn" href="/?crm=1&launch=1">
            <Icon name="doctor" />
            Staff Login
          </a>
        </div>
        <button
          className="hs-small hs-menu"
          aria-label="Menu"
          aria-expanded={open === "nav"}
          onClick={() => toggle("nav")}
        >
          <span className="hs-menu-icon" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
        </button>
      </div>
    </header>
  );
}

function Search({
  services,
  branch,
  departments,
  choose,
  onlineRequests,
}: {
  services: [string, string, string][];
  branch: string;
  departments: Department[];
  choose: (id: number) => void;
  onlineRequests: boolean;
}) {
  const [query, setQuery] = useState("");
  const [show, setShow] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const doctorList = useResource<PatientDoctor[]>(
    show && query.trim().length > 1 && onlineRequests ? "hospital/appointments/" : null,
  );
  const matches = (name: string) =>
    name.toLowerCase().includes(query.trim().toLowerCase());
  const list = departments.filter((d) => matches(d.name));
  const doctors = doctorList.value?.filter((d) => matches(d.display_name + " " + d.specialty)).slice(0, 5) ?? [];
  const links = [
    ["Lab reports", "View released medical results", go("my-reports")],
    ["Home sample collection", "Find lab tests eligible for home collection", collectionRoute],
    ...services,
  ].filter(([title, desc]) => matches(title + " " + desc));
  return (
    <div
      className="hs-discovery"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setShow(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape" && show) {
          e.preventDefault();
          input.current?.focus();
          setShow(false);
        }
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
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <path d="M12 22S4 14 4 9a8 8 0 0 1 16 0q0 5-8 13Z" />
            <circle cx="12" cy="9" r="3" />
          </svg>
          <b>{branch}</b>
        </span>
        <input
          ref={input}
          type="search"
          aria-label="Search doctors, departments and services"
          placeholder="Search doctors, departments or services"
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
        <div className="hs-pop" role="region" aria-label="Search results">
          {!list.length && !links.length && !doctors.length && (
            <p role="status">No results. Try a doctor, department or “reports”.</p>
          )}
          {doctors.map((doctor) => <a key={doctor.id} href={"#portal-doctor-" + doctor.id} onClick={() => setShow(false)}>
            {doctor.display_name} · {doctor.specialty}
          </a>)}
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
          {links.map(([name, , href]) => (
            <a key={href} href={href} onClick={() => setShow(false)}>
              {name}
            </a>
          ))}
        </div>
      )}
      <div className="hs-popular">
        Quick links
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
      </div>
    </div>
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
              {item.displayName} · {item.department} · {item.date}{" "}
              {item.rating && "★ " + item.rating}
            </p>
          </blockquote>
          {reviews.length > 1 && (
            <div className="hs-row">
              {[-1, 1].map((delta) => (
                <button
                  className="hs-btn"
                  key={delta}
                  onClick={() =>
                    setIndex((index + delta + reviews.length) % reviews.length)
                  }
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
      {p.reception_phone && (
        <a href={"tel:" + p.reception_phone}>Reception · {p.reception_phone}</a>
      )}
      {p.emergency_phone && (
        <a href={"tel:" + p.emergency_phone}>Emergency · {p.emergency_phone}</a>
      )}
      {p.opd_hours && <span>OPD · {p.opd_hours}</span>}
    </>
  );
}

export function HospitalLanding({ initial }: { initial?: AccessMode } = {}) {
  const [hash, setHash] = useState(location.hash);
  const info = useResource<Hospital>("hospital/");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [contactOpen, setContactOpen] = useState(false);
  const p = info.value?.profile || {};
  const services: [string, string, string][] = [
    [
      "Video Consultation",
      "Request a callback to arrange a video visit",
      go("video-consultation"),
    ],
    ["Find Doctors", "Browse by specialty", go("our-doctors")],
    ["Lab Tests", "Find tests and request collection", go("lab-tests")],
    ["Surgeries", "Explore procedures and request a callback", go("surgeries")],
  ];
  const service = serviceFor(hash);
  const emergency = hash === emergencyRoute || hash === ambulanceRoute;
  const homeCollection = hash === collectionRoute;
  const surgery = service?.id === "surgeries";
  const video = service?.id === "video-consultation";
  const lab = homeCollection || service?.id === "lab-tests";
  const reports = service?.id === "my-reports";
  const directory = service?.id === "our-doctors";
  const profileId =
    Number(/^#portal-doctor-(\d+)$/.exec(hash)?.[1]) || undefined;
  const unitId =
    Number(/^#portal-department-(\d+)$/.exec(hash)?.[1]) || undefined;
  const standalone =
    emergency || lab || reports || directory || video || surgery || !!profileId || !!unitId;
  const visit = service?.id === "appointments";
  const [doctor, setDoctor] = useState<number>();
  const dialog = initial === "staff" || hash === login;
  const [department, setDepartment] = useState<number>();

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
    if (
      [signup, "#portal-login", "#patient-login"].includes(hash) ||
      (service && !standalone && !visit)
    ) {
      replaceHash("#portal-services");
      return;
    }
    if (!dialog) {
      if (hash === ambulanceRoute) {
        document.getElementById("ambulance-request")?.scrollIntoView({ block: "start" });
      } else if (emergency) {
        window.scrollTo(0, 0);
      } else {
        document
          .getElementById(standalone || visit ? "website-care" : hash.slice(1))
          ?.scrollIntoView({ block: "start" });
      }
      if (service || standalone)
        document
          .getElementById(hash === ambulanceRoute ? "ambulance-title" : "service-title")
          ?.focus({ preventScroll: true });
    }
  }, [hash, service, standalone, visit, dialog, department, emergency]);

  useEffect(() => {
    if (!visit) setDoctor(undefined);
    if (!visit && hash !== go("find-care")) setDepartment(undefined);
  }, [hash, visit]);

  const name = brand.name || p.name || "CareOS";
  const departments = info.value?.departments || [];
  const onlineRequests = Boolean(info.value?.branch);
  const contact =
    p.address || p.emergency_phone || p.opd_hours || p.reception_phone;
  useEffect(() => {
    document.title = standalone
      ? (emergency ? "Emergency" : homeCollection ? "Home sample collection" : service?.label || (profileId ? "Doctor profile" : "Department")) +
        " | " +
        name
      : name + " | Appointments & patient services";
  }, [name, standalone, service, emergency, homeCollection, profileId]);
  async function choose(id: number) {
    if (pending) return;
    setPending(true);
    try {
      await post("hospital/", { department: id });
      setPending(false);
      setDepartment(id);
      location.hash = go("find-care");
    } catch {
      setPending(false);
      setError("Unable to select a department. Please retry.");
    }
  }
  function requestVisit(id?: number, unit?: number) {
    setDoctor(id);
    setDepartment(unit);
    location.hash = book;
  }
  const faqs = [...brand.faqs];
  if (p.opd_hours) faqs.push(["What are the OPD timings?", p.opd_hours]);
  if (p.reception_phone)
    faqs.push([
      "How can I contact reception?",
      "Call " + p.reception_phone + ".",
    ]);
  return (
    <>
      {dialog && (
        <AccessDialog
          initial="staff"
          name={name}
          close={() => (initial ? location.replace("/") : replaceHash(""))}
          complete={() => {
            history.replaceState(null, "", "/?crm=1");
            location.reload();
          }}
        />
      )}
      <div
        onClick={(event) => {
          if (
            event.defaultPrevented ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
          )
            return;
          const link = (event.target as Element)
            .closest("a")
            ?.getAttribute("href");
          if (link === "#portal-contact") {
            event.preventDefault();
            setContactOpen(true);
            return;
          }
          if (link === hash && service) {
            document.getElementById("website-care")?.scrollIntoView();
          }
        }}
        className="hs"
        id="portal-top"
        style={
          { "--blue": brand.primary, "--aqua": brand.accent } as CSSProperties
        }
      >
        {contact && (
          <div className="hs-info">
            <div className="hs-wrap hs-row">
              <Contact profile={p} />
            </div>
          </div>
        )}
        <Header name={name} />
        {emergency ? (
          <EmergencyPage profile={p} name={name} />
        ) : visit && (info.error || (info.value && !onlineRequests)) ? (
          <main id="website-care" className="hs-wrap website-service">
            <h1 id="service-title" tabIndex={-1}>Request an appointment</h1>
            <p role="status">Online appointment requests are currently unavailable.</p>
            <a className="hs-btn" href="#portal-contact">Hospital contact details</a>
          </main>
        ) : visit ? (
          <GuestVisit
            key={hash + department}
            departments={departments}
            selected={department}
            doctor={doctor}
          />
        ) : directory || profileId || unitId ? (
          <main id="website-care">
            <Directory
              key={hash}
              unit={unitId}
              profile={profileId}
              departments={departments}
              book={requestVisit}
            />
          </main>
        ) : surgery ? (
          <Surgeries phone={p.reception_phone} onlineRequests={onlineRequests} />
        ) : video ? (
          <VideoConsultation departments={departments} onlineRequests={onlineRequests} />
        ) : lab || reports ? (
          <main id="website-care" className="lab-page">
            <section
              className="hs-wrap patient-portal website-service"
              aria-labelledby="service-title"
            >
              <a href="#portal-services">← Back to services</a>
              <div className="service-title">
                <span className="portal-tool-icon">
                  <Icon name="lab" />
                </span>
                <div>
                  <h1 id="service-title" tabIndex={-1}>
                    {homeCollection ? "Home sample collection" : service?.label}
                  </h1>
                  <p>{homeCollection ? "Choose a lab test eligible for home collection." : service?.description}</p>
                </div>
              </div>
              {reports ? (
                <LabReports />
              ) : onlineRequests ? (
                <LabTests key={hash} facility={info.value?.branch || name} contacts={p} initialMode={homeCollection ? "home" : "centre"} />
              ) : (
                <div className="lab-shop">
                  <p role="status">Online lab requests are currently unavailable.</p>
                  <a className="hs-btn" href={go("my-reports")}>View released reports</a>
                </div>
              )}
            </section>
          </main>
        ) : (
          <main>
            <section className="care-hero">
              <HospitalFilm />
              <div className="hs-wrap hero-layout">
                <div className="hero-intro">
                  <span className="eyebrow">
                    <i /> Patient services
                  </span>
                  <h1>
                    Your Health.
                    <br />
                    <em>Our Priority.</em>
                  </h1>
                  <p>
                    Find a specialist, request an appointment or view your medical reports.
                  </p>
                  <div className="hs-row">
                    <a className="hs-btn" href={book}>
                      <Icon name="calendar" /> Request an appointment
                    </a>
                    <a className="hs-btn hs-outline" href={go("our-doctors")}>
                      Browse departments <span aria-hidden="true">→</span>
                    </a>
                    <a className="hs-btn emergency-entry" href={emergencyRoute}>Emergency</a>
                  </div>
                </div>
              </div>
            </section>
            <div className="care-home-light">
              <div className="hs-wrap care-hub">
                <div className="care-hub-tools">
                  <Search services={services} branch={info.value?.branch || name}
                    departments={departments} choose={choose} onlineRequests={onlineRequests} />
                  <nav className="care-hub-shortcuts" aria-label="Patient shortcuts">
                    {shortcuts.map(([title, href, icon]) => <a key={href} href={href}><Icon name={icon} />{title}</a>)}
                  </nav>
                </div>
                <Directory featured departments={departments} book={requestVisit} />
                {pending && <p className="hs-error" role="status">Finding doctors…</p>}
                {error && <p className="hs-error" role="alert">{error} <button onClick={() => setError("")}>Dismiss</button></p>}
              </div>
            </div>
            <section className="care-home-dark care-services" id="portal-services" aria-labelledby="hub-services">
              <div className="hs-wrap care-hub-panel">
                <div className="care-hub-title">
                  <h2 id="hub-services">Healthcare Services</h2>
                </div>
                <div className="care-hub-tiles">
                  {serviceTiles.map(([title, href, icon]) => <a key={href} href={href}><Icon name={icon} />{title}</a>)}
                </div>
              </div>
            </section>
            <div className="care-home-light">
              <div className="hs-wrap care-hub-support">
                <article className="care-location-card">
                  <img src={brand.building || building} alt={brand.building ? "Hospital exterior" : "Illustrative hospital exterior"} loading="lazy" />
                  <div>
                    <h2>Hospital Location</h2>
                    <p>{p.address || "Hospital address is currently unavailable."}</p>
                    {brand.directions || p.address ? <a className="hs-btn"
                      href={brand.directions || "https://www.google.com/maps/dir/?api=1&destination=" + encodeURIComponent(p.address || "")}
                      target="_blank" rel="noopener noreferrer">Get Directions</a> :
                      <a href="#portal-contact">Contact details →</a>}
                  </div>
                </article>
                <article className="care-urgent-card">
                  <Icon name="ambulance" />
                  <div>
                    <h2>Need Immediate Help?</h2>
                    <p>Request an ambulance or contact emergency services.</p>
                    <a className="hs-btn emergency-entry" href={ambulanceRoute}>Request Ambulance →</a>
                  </div>
                </article>
              </div>
              <Stories />
            </div>
            <section className="care-home-contact">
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
                  <a href="#portal-contact" className="hs-btn hs-outline">Open contact form</a>
                  {brand.email && (
                    <a href={"mailto:" + brand.email}>{brand.email}</a>
                  )}
                  {brand.visitingHours && (
                    <p>Visiting hours · {brand.visitingHours}</p>
                  )}
                  {brand.mapImage && (
                    <img
                      loading="lazy"
                      src={brand.mapImage}
                      alt="Hospital location map"
                    />
                  )}
                  {brand.directions && (
                    <a href={brand.directions}>Get Directions ↗</a>
                  )}
                  {brand.whatsapp && (
                    <a href={brand.whatsapp}>WhatsApp enquiry ↗</a>
                  )}
                  {!contact && !brand.email && (
                    <p>Public contact details are currently unavailable.</p>
                  )}
                </aside>
              </div>
            </section>
          </main>
        )}
        <footer>
          <div className="hs-wrap">
            <div className="hs-grid">
              <div>
                {identity(name)}
                <p>Appointments and patient services in one place.</p>
              </div>
              <div>
                <h3>Hospital</h3>
                <details id="portal-about">
                  <summary>About Us</summary>
                  <p>{brand.introduction || p.description || "Find a specialist, request a visit and access released reports."}</p>
                  {brand.about.map(([label, desc]) => <p key={label}><strong>{label}</strong> · {desc}</p>)}
                  {brand.statistics.map(([label, value]) => <p key={label}><strong>{value}</strong> {label}</p>)}
                </details>
                {nav.slice(1).filter(([, u]) => u !== "#portal-contact").map(([t, u]) => (
                  <a key={u} href={u}>
                    {t}
                  </a>
                ))}
              </div>
              <div>
                <h3>Patients</h3>
                <a href={book}>Book appointment</a>
                <a href={go("my-reports")}>Reports</a>
                <a href="#portal-faq">FAQs</a>
              </div>
              <div>
                <h3>Connect</h3>
                <Contact profile={p} />
                <a href="#portal-contact">Contact us</a>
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
        {(contactOpen || hash === contactFormRoute) && <ContactDialog close={() => {
          setContactOpen(false);
          if (hash === contactFormRoute) replaceHash("");
        }} />}
        <nav aria-label="Mobile shortcuts" className="hs-bottom">
          <a href="#portal-top">
            <Icon name="home" />
            Home
          </a>
          <a href={go("our-doctors")}>
            <Icon name="doctor" />
            Our Doctors
          </a>
          <a href={book}>
            <Icon name="calendar" />
            Book Appointment
          </a>
          <a href={go("my-reports")}>
            <Icon name="file" />
            Reports
          </a>
        </nav>
      </div>
    </>
  );
}
