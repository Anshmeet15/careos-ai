import { facilityDisplayName } from "./displayNames";
import { Directory } from "./publicCare";
import { Surgeries } from "./surgeries";
import { VideoConsultation } from "./videoConsultation";
import { LabTests } from "./labRequests";
import { GuestVisit } from "./guestVisit";
import { EmergencyHelp } from "./emergencyHelp";
import { HospitalAbout } from "./hospitalAbout";
import { LabReports, serviceFor, serviceHash as go, type PatientDoctor } from "./patientPortal";
import { AccessDialog, type AccessMode } from "./accessDialog";
import { useEffect, useState, type CSSProperties } from "react";
import { Icon } from "./icons";
import { post, useResource } from "./live";
import { brand } from "./hospitalConfig";
import { CareOSMark } from "./branding";
import consultationVideo from "./doctor-consultation.mp4";
import consultationStill from "./doctor-consultation.webp";
import building from "./hospital-photos/hospital-building.webp";
import delhiMap from "./hospital-photos/delhi-location.webp";
import videoConsultationPhoto from "./hospital-photos/service-video-consultation.webp";
import doctorsPhoto from "./hospital-photos/service-doctors.webp";
import labTestsPhoto from "./hospital-photos/service-lab-tests.webp";
import surgeriesPhoto from "./hospital-photos/service-surgeries.webp";
import "./hospital.css";

type ServiceCard = {
  title: string;
  description: string;
  href: string;
  photo: string;
  photoPosition?: string;
};

const popularServices: ServiceCard[] = [
  {
    title: "Instant Video Consultation",
    description: "Choose a specialist and request a call",
    href: go("video-consultation"),
    photo: videoConsultationPhoto,
    photoPosition: "40% 75%",
  },
  {
    title: "Find Doctors Near You",
    description: "Browse hospital doctors",
    href: go("our-doctors"),
    photo: doctorsPhoto,
    photoPosition: "50% 15%",
  },
  {
    title: "Lab Tests",
    description: "Find tests, book and view reports",
    href: go("lab-tests"),
    photo: labTestsPhoto,
  },
  {
    title: "Surgeries",
    description: "Explore procedures and request a callback",
    href: go("surgeries"),
    photo: surgeriesPhoto,
  },
];

function HospitalFilm() {
  const [reducedMotion, setReducedMotion] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [playing, setPlaying] = useState(false);
  useEffect(() => {
    const preference = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => {
      setPlaying(false);
      setReducedMotion(preference.matches);
    };
    preference.addEventListener("change", sync);
    return () => preference.removeEventListener("change", sync);
  }, []);
  return (
    <div className="hero-media">
      <img
        className="film-still"
        alt=""
        src={brand.banner || consultationStill}
        fetchPriority="high"
      />
      {!reducedMotion && (
        <video
          className={playing ? "is-playing" : undefined}
          aria-hidden="true"
          autoPlay
          muted
          playsInline
          loop
          src={consultationVideo}
          onPlaying={() => setPlaying(true)}
          onError={() => setPlaying(false)}
        />
      )}
    </div>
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
  ["Hospital Location", "#portal-contact"],
];

function identity(name: string, onDark = false) {
  return (
    <a className="hs-brand" href="#portal-top">
      {brand.logo ? <img src={brand.logo} alt="" /> : <CareOSMark onDark={onDark} />}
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

function Header({ name, profile }: { name: string; profile: Hospital["profile"] }) {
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
        <EmergencyHelp emergency_phone={profile.emergency_phone} reception_phone={profile.reception_phone} />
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
  services: ServiceCard[];
  branch: string;
  departments: Department[];
  choose: (id: number) => void;
}) {
  const [query, setQuery] = useState("");
  const [show, setShow] = useState(false);
  const matches = (name: string) =>
    name.toLowerCase().includes(query.trim().toLowerCase());
  const list = departments.filter((d) => matches(d.name));
  const links = services.filter(({ title, description }) => matches(title + " " + description));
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
          {links.map(({ title, href }) => (
            <a key={href} href={href} onClick={() => setShow(false)}>
              {title}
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
  status,
}: {
  list: Department[];
  choose: (id: number) => void;
  status?: string;
}) {
  const [all, setAll] = useState(false);
  return (
    <section id="portal-departments" className="hs-wrap hs-section" aria-labelledby="department-title">
      <div className="department-banner">
        <div>
          <h2 id="department-title">Departments</h2>
          <p>Find the right specialty for your visit.</p>
        </div>
        {list.length > 4 && (
          <button className="hs-btn hs-outline" type="button" aria-expanded={all}
            aria-controls="department-list" onClick={() => setAll(!all)}>
            {all ? "Show fewer" : "View All Departments"}
          </button>
        )}
      </div>
      {!list.length && <p role="status">{status || "Department listings are currently unavailable."}</p>}
      <div id="department-list" className="department-grid">
        {list.slice(0, all ? undefined : 4).map((d) => {
          const info = brand.departments[d.name];
          return (
            <article className="hs-card" key={d.id}>
              <img
                className="department-photo"
                loading="lazy"
                src={info?.image || building}
                style={{ objectPosition: info?.imagePosition }}
                alt=""
              />
              <div className="department-card-body">
                <h3>{d.name}</h3>
                {info?.description && <p>{info.description}</p>}
                <div className="department-card-actions">
                  <a href={"#portal-department-" + d.id}>Explore department →</a>
                  <button className="hs-btn" type="button" onClick={() => choose(d.id)}>
                    Book Appointment
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </div>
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

const delhiPreview = {
  address: "Connaught Place, New Delhi, Delhi 110001",
  phone: "+91 00000 00000",
  email: "reception@careos.example",
};

function HospitalLocation({ name, profile }: { name: string; profile: Hospital["profile"] }) {
  const publishedAddress = profile.address?.trim();
  const preview = !publishedAddress && !brand.mapImage && !brand.directions &&
    ["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname);
  const address = publishedAddress || (preview ? delhiPreview.address : undefined);
  const mapImage = preview ? delhiMap : brand.mapImage;
  const directions = brand.directions || (address
    ? `https://www.google.com/maps/dir/?${new URLSearchParams({ api: "1", destination: address })}`
    : undefined);
  const hours = brand.visitingHours || profile.opd_hours;

  return (
    <section id="portal-contact" className="hs-wrap hs-section" aria-labelledby="hospital-location-title">
      <h2 id="hospital-location-title">Hospital Location</h2>
      <div className="hospital-location-card">
        <div className="hospital-location-media">
          <img
            className={brand.mapImage ? "hospital-location-map" : undefined}
            src={mapImage || brand.building || building}
            alt={preview ? "Map showing the sample pin in Connaught Place, New Delhi" : mapImage ? `Location map for ${name}` : ""}
            loading="lazy"
          />
          {preview && (
            <a className="hospital-map-credit" href="https://www.openstreetmap.org/copyright"
              target="_blank" rel="noopener noreferrer">
              © OpenStreetMap contributors
            </a>
          )}
        </div>
        <div className="hospital-location-details">
          <h3>{name}</h3>
          {preview && <p className="hospital-location-preview">Sample location</p>}
          {address ? <address>{address}</address> : <p>The hospital address is currently unavailable.</p>}
          {hours && <p>{brand.visitingHours ? "Visiting hours" : "OPD hours"} · {hours}</p>}
          <div className="hospital-location-actions">
            {directions && (
              <a className="hs-btn" href={directions} target="_blank" rel="noopener noreferrer">
                Get directions ↗
              </a>
            )}
            <Contact profile={{ reception_phone: profile.reception_phone, emergency_phone: profile.emergency_phone }} />
            {brand.email && <a href={`mailto:${brand.email}`}>Email reception</a>}
            {preview && !profile.reception_phone && <span>Phone · {delhiPreview.phone}</span>}
            {preview && !brand.email && <span>Email · {delhiPreview.email}</span>}
            {brand.whatsapp && <a href={brand.whatsapp}>WhatsApp enquiry ↗</a>}
          </div>
        </div>
      </div>
    </section>
  );
}

export function HospitalLanding({ initial }: { initial?: AccessMode } = {}) {
  const [hash, setHash] = useState(location.hash);
  const info = useResource<Hospital>("hospital/");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const p = info.value?.profile || {};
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
  const doctorDirectory = useResource<PatientDoctor[]>(
    directory || profileId || unitId || !standalone ? "hospital/appointments/" : null,
  );
  const [doctor, setDoctor] = useState<number>();
  const [bookingVersion, restartBooking] = useState(0);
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
    if (hash === "#portal-apollo-overview") {
      replaceHash("#portal-about");
      return;
    }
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

  const name = brand.name || (p.name ? facilityDisplayName(p.name) : "CareOS");
  const branch = info.value?.branch ? facilityDisplayName(info.value.branch) : name;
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
            if (visit) {
              setDoctor(undefined);
              setDepartment(undefined);
              restartBooking((value) => value + 1);
            }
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
        <Header name={name} profile={p} />
        {visit ? (
          <GuestVisit
            key={`${bookingVersion}:${department}:${doctor}`}
            directory={doctorDirectory}
            departments={departments}
            selected={department}
            doctor={doctor}
          />
        ) : directory || profileId || unitId ? (
          <main id="website-care">
            <Directory
              key={hash}
              directory={doctorDirectory}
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
                <LabTests facility={branch} contacts={p} />
              )}
            </section>
          </main>
        ) : (
          <main>
            <section className="care-hero">
              <HospitalFilm />
              <div className="hero-layout">
                <div className="hero-intro">
                  <span className="eyebrow">{name} · Patient services</span>
                  <h1>
                    Your Health.
                    <br />
                    <em>Our Priority.</em>
                  </h1>
                  <p>
                    Find the right specialist, request an appointment, and access
                    your hospital reports in one place.
                  </p>
                  <div className="hs-row">
                    <a className="hs-btn" href={book}>
                      <Icon name="calendar" /> Book an Appointment
                    </a>
                    <a className="hs-btn hs-outline" href="#portal-departments">
                      Explore Departments <span>→</span>
                    </a>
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
            <HospitalAbout
              name={name}
              description={p.description}
              departmentCount={departments.length}
              doctorCount={doctorDirectory.value?.length || 0}
            />
            <Directory featured directory={doctorDirectory} departments={departments} book={requestVisit} />
            <section
              className="hs-wrap quick-care"
              aria-label="Quick appointment booking"
            >
              <div>
                <h2>Plan your visit</h2>
                <p>Find a department or service</p>
              </div>
              <Search
                services={popularServices}
                branch={branch}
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
                {popularServices.map(({ title, description, href, photo, photoPosition }) => (
                  <a key={title} href={href}>
                    <img className="service-photo" src={photo} alt="" loading="lazy"
                      decoding="async" style={{ objectPosition: photoPosition }} />
                    <h3>{title}</h3>
                    <p>{description}</p>
                  </a>
                ))}
              </div>
            </section>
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
              <Departments list={departments} choose={choose} status={
                info.error ? "Department listings are unavailable. Please try again later."
                  : !info.value ? "Loading departments…" : undefined
              } />
            </div>
            <Stories />
            {(!brand.facilities.length || !brand.testimonials.length) && (
              <section id="portal-visit-guide" className="hs-wrap visit-guide" aria-label="Planning your visit">
                {!brand.facilities.length && (
                  <article className="visit-facilities">
                    <img src={building} alt="" loading="lazy" decoding="async" />
                    <div className="visit-facilities-content">
                      <h2>Hospital facilities</h2>
                      <strong>{branch}</strong>
                      <p>{p.address || "Find directions and reception contact details."}</p>
                      <a className="hs-btn hs-outline" href="#portal-contact">Hospital location →</a>
                    </div>
                  </article>
                )}
                {!brand.testimonials.length && (
                  <article className="visit-experience">
                    <h2>Your patient experience</h2>
                    <ol className="visit-experience-steps">
                      <li>
                        <Icon name="calendar" />
                        <div>
                          <strong>Request a visit</strong>
                          <p>Choose a doctor and an available time.</p>
                        </div>
                      </li>
                      <li>
                        <Icon name="people" />
                        <div>
                          <strong>Confirm with reception</strong>
                          <p>Reception will call to confirm your appointment.</p>
                        </div>
                      </li>
                      <li>
                        <Icon name="file" />
                        <div>
                          <strong>Check your records</strong>
                          <p>Sign in to see your reports after your visit.</p>
                        </div>
                      </li>
                    </ol>
                    <a className="hs-btn" href="/?patient=1&access=existing">
                      Open patient portal →
                    </a>
                  </article>
                )}
              </section>
            )}
            <section className="hs-tint">
              <div className="hs-wrap hs-section" id="portal-faq">
                <h2>Frequently asked questions</h2>
                {faqs.map(([q, a]) => (
                  <details key={q}>
                    <summary>{q}</summary>
                    <p>{a}</p>
                  </details>
                ))}
              </div>
            </section>
            <HospitalLocation name={name} profile={p} />
          </main>
        )}
        <footer id="portal-footer">
          <div className="hs-wrap">
            <div className="hs-grid">
              <div>
                {identity(name, true)}
                <p>Appointments and patient services in one place.</p>
              </div>
              <div>
                <h3>Hospital</h3>
                {nav.slice(1, -1).map(([t, u]) => (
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
                <a href="#portal-contact">Hospital location</a>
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
