import { Directory } from "./publicCare";
import { Surgeries } from "./surgeries";
import { VideoConsultation } from "./videoConsultation";
import { LabTests } from "./labRequests";
import { GuestVisit } from "./guestVisit";
import { LabReports, serviceFor, serviceHash as go } from "./patientPortal";
import { AccessDialog, type AccessMode } from "./accessDialog";
import { useRef, useEffect, useState, type CSSProperties } from "react";
import { Icon } from "./icons";
import { post, useResource } from "./live";
import { brand } from "./hospitalConfig";
import walk from "./hospital-walk.mp4";
import team from "./team.webp";
import building from "./hospital-exterior.webp";
import "./hospital.css";

function HospitalFilm() {
  const film = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const video = film.current!;
    const preference = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      if (preference.matches) video.pause();
      else void video.play().catch(() => setPlaying(false));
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
      {!failed && (
        <>
          <video
            ref={film}
            aria-hidden="true"
            muted
            playsInline
            loop
            preload="none"
            src={walk}
            onPlaying={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onError={() => setFailed(true)}
          />
          <button
            type="button"
            className="film-control"
            aria-label={
              playing ? "Pause background video" : "Play background video"
            }
            onClick={() => {
              const v = film.current!;
              if (v.paused) void v.play().catch(() => setFailed(true));
              else v.pause();
            }}
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                d={playing ? "M5 4h5v16H5zM14 4h5v16h-5z" : "M6 3v18l15-9z"}
              />
            </svg>
          </button>
        </>
      )}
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
const nav = [
  ["Home", "#portal-top"],
  ["Our Doctors", go("our-doctors")],
  ["Services", "#portal-services"],
  ["Departments", "#portal-departments"],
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
        {identity(name)}
        <nav aria-label="Main" className={open === "nav" ? "expanded" : ""}>
          {nav.map(([text, url]) => (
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
            Book Appointment
          </a>
          <a
            className="hs-btn hs-patient-login"
            href="/?patient=1&access=existing"
          >
            Patient Login
          </a>
          <a className="hs-btn" href="/?crm=1&launch=1">
            Staff Login
          </a>
        </div>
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
  services,
  branch,
  departments,
  choose,
}: {
  services: [string, string, string][];
  branch: string;
  departments: Department[];
  choose: (id: number) => void;
}) {
  const [query, setQuery] = useState("");
  const [show, setShow] = useState(false);
  const matches = (name: string) =>
    name.toLowerCase().includes(query.trim().toLowerCase());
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
          {!list.length && !links.length && (
            <p role="status">No results. Try a department name or “reports”.</p>
          )}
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
      </div>
    </div>
  );
}

function Departments({
  list,
  choose,
}: {
  list: Department[];
  choose: (id: number) => void;
}) {
  const [all, setAll] = useState(false);
  return (
    <section id="portal-departments" className="hs-wrap hs-section">
      <span className="eyebrow">Departments</span>
      <h2>Find the right specialty</h2>
      {!list.length && <p>Department listings are currently unavailable.</p>}
      <div className="hs-grid">
        {list.slice(0, all ? undefined : 4).map((d) => {
          const info = brand.departments[d.name];
          return (
            <article className="hs-card" key={d.id}>
              <img
                className="hs-round"
                loading="lazy"
                src={info?.image || building}
                alt=""
              />
              <h3>{d.name}</h3>
              <p>{info?.description || "Find care in " + d.name + "."}</p>
              <a href={"#portal-department-" + d.id}>Explore department →</a>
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
  const p = info.value?.profile || {};
  const services: [string, string, string][] = [
    [
      "Instant Video Consultation",
      "Choose a specialist and request a call",
      go("video-consultation"),
    ],
    ["Find Doctors Near You", "Browse hospital doctors", go("our-doctors")],
    ["Lab Tests", "Find tests, book and view reports", go("lab-tests")],
    ["Surgeries", "Explore procedures and request a callback", go("surgeries")],
  ];
  const service = serviceFor(hash);
  const surgery = service?.id === "surgeries";
  const video = service?.id === "video-consultation";
  const lab = service?.id === "lab-tests";
  const reports = service?.id === "my-reports";
  const directory = service?.id === "our-doctors";
  const profileId =
    Number(/^#portal-doctor-(\d+)$/.exec(hash)?.[1]) || undefined;
  const unitId =
    Number(/^#portal-department-(\d+)$/.exec(hash)?.[1]) || undefined;
  const standalone =
    lab || reports || directory || video || surgery || !!profileId || !!unitId;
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
      document
        .getElementById(standalone || visit ? "website-care" : hash.slice(1))
        ?.scrollIntoView({ block: "start" });
      if (service || standalone)
        document
          .getElementById("service-title")
          ?.focus({ preventScroll: true });
    }
  }, [hash, service, standalone, visit, dialog, department]);

  useEffect(() => {
    if (!visit) setDoctor(undefined);
    if (!visit && hash !== go("find-care")) setDepartment(undefined);
  }, [hash, visit]);

  const name = brand.name || p.name || "CareOS";
  const departments = info.value?.departments || [];
  const contact =
    p.address || p.emergency_phone || p.opd_hours || p.reception_phone;
  useEffect(() => {
    document.title = standalone
      ? (service?.label || (profileId ? "Doctor profile" : "Department")) +
        " | " +
        name
      : name + " | Appointments & patient services";
  }, [name, standalone, service]);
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
        {visit ? (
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
              selected={department}
              departments={departments}
              book={requestVisit}
            />
          </main>
        ) : surgery ? (
          <Surgeries phone={p.reception_phone} />
        ) : video ? (
          <VideoConsultation departments={departments} />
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
                    {service.label}
                  </h1>
                  <p>{service.description}</p>
                </div>
              </div>
              {reports ? (
                <div className="lab-shop">
                  <LabReports />
                </div>
              ) : (
                <LabTests facility={info.value?.branch || name} contacts={p} />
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
                    <i /> CareOS · Patient services
                  </span>
                  <h1>
                    Your Health.
                    <br />
                    <em>Our Priority.</em>
                  </h1>
                  <p>
                    Discover trusted healthcare, connect with experienced
                    specialists, and manage your healthcare journey through one
                    seamless platform.
                  </p>
                  <div className="hs-row">
                    <a className="hs-btn" href={book}>
                      <Icon name="calendar" /> Book an Appointment
                    </a>
                    <a className="hs-btn hs-outline" href="#portal-departments">
                      Explore Departments <span>→</span>
                    </a>
                  </div>
                  <div className="trust-line">
                    <span>✓ Private patient access</span>
                    <span>✓ Reception follow-up</span>
                  </div>
                </div>
                <div className="hero-visual">
                  <a href={go("our-doctors")}>
                    <Icon name="doctor" />
                    <span>
                      <strong>Find a specialist</strong>Browse doctor profiles
                    </span>
                    ↗
                  </a>
                  <a href={go("my-reports")}>
                    <Icon name="file" />
                    <span>
                      <strong>Medical reports</strong>View released results
                    </span>
                    ↗
                  </a>
                </div>
              </div>
            </section>
            <section
              className="hs-wrap quick-care"
              aria-label="Quick appointment booking"
            >
              <div>
                <h2>Plan your visit</h2>
                <p>Find a department or service</p>
              </div>
              <Search
                services={services}
                branch={info.value?.branch || name}
                departments={departments}
                choose={choose}
              />
            </section>
            <section
              className="hs-wrap home-services"
              aria-label="Services"
              id="portal-services"
            >
              <div className="care-heading">
                <div>
                  <span className="eyebrow">Care at your fingertips</span>
                  <h2>Popular services</h2>
                </div>
                <a href={go("my-reports")}>View reports →</a>
              </div>
              <div className="care-cards" id="portal-doctors">
                {services.map(([title, description, href]) => (
                  <a key={title} href={href}>
                    <span className="care-photo" aria-hidden="true" />
                    <h3>{title}</h3>
                    <p>{description}</p>
                  </a>
                ))}
              </div>
            </section>
            <Directory featured departments={departments} book={requestVisit} />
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
                  src={brand.building || building}
                  loading="lazy"
                  alt={
                    brand.building
                      ? "Hospital exterior"
                      : "Illustrative hospital exterior"
                  }
                />
                {!brand.building && (
                  <figcaption>Illustrative hospital exterior</figcaption>
                )}
              </figure>
              <div>
                <span className="eyebrow">About {name}</span>
                <h2>Why choose {name}?</h2>
                <p>
                  {brand.introduction ||
                    p.description ||
                    "Request a visit, explore lab tests and access released reports from home."}
                </p>
                {brand.about.map(([label, desc]) => (
                  <div key={label}>
                    <h3>{label}</h3>
                    <p>{desc}</p>
                  </div>
                ))}

                {[
                  "Book appointments online",
                  "Request home collection",
                  "View released reports by mobile OTP",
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
            {(!brand.facilities.length || !brand.testimonials.length) && (
              <section className="hs-wrap visit-guide">
                {!brand.facilities.length && (
                  <article>
                    <Icon name="home" />
                    <h2>Hospital facilities</h2>
                    <p>{info.value?.branch || name}</p>
                    <p>
                      {p.address ||
                        "Contact reception for directions and facility information."}
                    </p>
                    <a href="#portal-contact">Contact the hospital →</a>
                  </article>
                )}
                {!brand.testimonials.length && (
                  <article>
                    <Icon name="people" />
                    <h2>Your patient experience</h2>
                    <p>
                      Request a visit, confirm a time with reception and check
                      your records after your consultation.
                    </p>
                    <a href="/?patient=1&access=existing">
                      Open patient portal →
                    </a>
                  </article>
                )}
              </section>
            )}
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
                {nav.slice(1).map(([t, u]) => (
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
