import { useState } from "react";
import { Icon, type IconName } from "./icons";
import { AmbulanceForm, useAmbulanceConfig } from "./ambulanceRequest";
import building from "./hospital-exterior.webp";
import "./emergency.css";

type Contact = { emergency_phone?: string; address?: string };

const services: { title: string; detail: string; icon: IconName }[] = [
  { title: "Trauma & Accident Care", detail: "Serious injuries and accidents.", icon: "doctor" },
  { title: "Cardiac Emergency", detail: "Urgent heart-related concerns.", icon: "doctor" },
  { title: "Critical Care & ICU", detail: "Care for critically ill patients.", icon: "bed" },
  { title: "Pediatric Emergency", detail: "Urgent care for infants and children.", icon: "people" },
];

function telephone(value?: string) {
  const number = value?.trim().replace(/[\s().-]/g, "") ?? "";
  return /^\+?\d{7,15}$/.test(number) ? "tel:" + number : undefined;
}

export function EmergencyPage({ profile, name }: { profile: Contact; name: string }) {
  const configuration = useAmbulanceConfig();
  const dispatch = configuration.data?.enabled ? configuration.data : undefined;
  const emergencyPhone = dispatch ? dispatch.phone : profile.emergency_phone;
  const hospitalPhone = telephone(emergencyPhone);
  const call = hospitalPhone ?? "tel:112";
  const phoneLabel = hospitalPhone ? emergencyPhone : "112 (India emergency services)";
  const address = (dispatch ? dispatch.address : profile.address)?.trim();
  const destination = address && encodeURIComponent(address);
  const directions = destination && "https://www.google.com/maps/dir/?api=1&destination=" + destination;
  const [map, showMap] = useState(false);
  return <main className="emergency-page" id="website-care">
    <section className="emergency-hero" aria-labelledby="service-title">
      <div className="hs-wrap emergency-intro">
        {configuration.data?.support_24h && <span className="emergency-badge">24/7 Emergency Support</span>}
        <h1 id="service-title" tabIndex={-1}>Need an Ambulance? We&rsquo;re Here to Help.</h1>
        <p>Share your pickup address with the hospital emergency team.</p>
        <div className="emergency-actions">
          <a className="hs-btn emergency-call" href="#ambulance-request" onClick={(event) => {
            event.preventDefault();
            document.getElementById("ambulance-title")?.focus({ preventScroll: true });
            document.getElementById("ambulance-request")?.scrollIntoView({ block: "start" });
          }}>Request Ambulance Now</a>
          <a className="hs-btn emergency-secondary" href={call}>Call Emergency</a>
          {directions && <a className="hs-btn emergency-secondary" href={directions} target="_blank" rel="noopener noreferrer">Get Directions</a>}
        </div>
        <p className="emergency-number">{hospitalPhone ? "Hospital emergency line" : "India emergency services"} · <a href={call}>{hospitalPhone ? emergencyPhone : "112"}</a></p>
      </div>
    </section>

    <div className="hs-wrap emergency-content">
      <AmbulanceForm config={configuration.data} failed={configuration.error} call={call} />
      <section aria-labelledby="emergency-services">
        <h2 id="emergency-services">Emergency services</h2>
        <p className="emergency-note">Call to confirm which services are available at the hospital.</p>
        <div className="emergency-services">{services.map(({ title, detail, icon }) => <article className="emergency-card" key={title}>
          <div className="emergency-service-image" aria-hidden="true" />
          <div><h3><Icon name={icon} />{title}</h3><p>{detail}</p></div>
        </article>)}</div>
      </section>

      <section className="emergency-location emergency-card" aria-labelledby="emergency-location">
        <img src={building} alt="Illustrative hospital exterior" loading="lazy" />
        <div>
          <h2 id="emergency-location">Hospital location</h2>
          {address ? <>
            <address><strong>{dispatch?.hospital_name || name}</strong><br />{address}</address>
            <div className="emergency-actions">
              <a className="hs-btn" href={directions} target="_blank" rel="noopener noreferrer">Get Directions</a>
              {!map && <button className="hs-btn hs-outline" type="button" onClick={() => showMap(true)}>Show Google Map</button>}
            </div>
            {map && <iframe title="Google Maps hospital location" src={"https://maps.google.com/maps?q=" + destination + "&output=embed"} loading="lazy" referrerPolicy="no-referrer" />}
          </> : <p>Hospital address is currently unavailable.</p>}
        </div>
      </section>

      <aside className="emergency-information" aria-labelledby="emergency-information">
        <h2 id="emergency-information">Important information</h2>
        <ul>
          <li>Bring previous medical reports if available.</li>
          <li>Share relevant medical history.</li>
          <li>Don&rsquo;t delay emergency treatment.</li>
          <li>For life-threatening emergencies in India, <a href="tel:112">call 112</a>.</li>
        </ul>
      </aside>
    </div>

    <a className="emergency-float" href={call} aria-label={"Call emergency: " + phoneLabel}>
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" d="M6 3h4l1 5-3 2c1 3 3 5 6 6l2-3 5 1v4c0 2-2 3-4 3C9 20 4 15 3 7c0-2 1-4 3-4Z"/></svg>
      <span>Call <span className="sr-only">emergency</span></span>
    </a>

  </main>;
}
