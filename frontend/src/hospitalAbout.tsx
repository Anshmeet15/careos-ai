import { HospitalMotion } from "./hospitalMotion";
import { appointmentSteps } from "./guestVisit";
import { brand } from "./hospitalConfig";
import { CareOSMark } from "./branding";
import building from "./hospital-photos/hospital-building.webp";
import ward from "./hospital-photos/hospital-ward.webp";
import operatingRoom from "./hospital-photos/operating-room.webp";
import patientRoom from "./hospital-photos/patient-room.webp";
import paediatricCare from "./hospital-photos/paediatric-care.webp";

const photos = [
  { src: brand.building || building, alt: "Hospital exterior" },
  { src: ward, alt: "Hospital ward with curtained beds" },
  { src: operatingRoom, alt: "Operating room with a surgical table and overhead lights" },
  { src: patientRoom, alt: "Patient beds beside large windows" },
  { src: paediatricCare, alt: "A child resting in a hospital bed" },
];

export function HospitalAbout({
  name,
  description,
  departmentCount,
  doctorCount,
}: {
  name: string;
  description?: string;
  departmentCount: number;
  doctorCount: number;
}) {
  const statistics = brand.statistics.length ? brand.statistics : [
    ["Listed departments", departmentCount],
    ["Listed doctor profiles", doctorCount],
    ["Steps to request a visit", appointmentSteps.length],
    ["Lab collection options", 2],
  ].filter(([, value]) => value);

  return (
    <section
      className="hospital-about"
      id="portal-about"
      aria-labelledby="hospital-about-title"
    >
      <div className="hs-wrap hs-section hospital-about-inner">
        <div className="hospital-about-intro">
          <h2 id="hospital-about-title">
            <CareOSMark />
            <span>About <em>{name}</em></span>
          </h2>
          <div className="hospital-about-copy">
            <p>
              {brand.introduction ||
                description ||
                `${name} helps patients plan hospital visits and follow up on their care online. Browse departments and doctor profiles, check available times and send an appointment request to reception. You can also request a lab centre visit or home collection where available, and access released reports through the patient portal or with your registered mobile number.`}
            </p>
            {brand.about.map(([label, detail]) => (
              <p key={label}><strong>{label}</strong> · {detail}</p>
            ))}
          </div>
        </div>
        <dl className="hospital-about-metrics">
          {statistics.map(([label, value]) => (
            <div key={label}>
              <dt>{label === "Listed departments" ? <a href="#portal-departments">{label}</a> : label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <figure className="hospital-gallery">
          <HospitalMotion label="Hospital photos" count={photos.length}>
            {(repeat) => photos.map(({ src, alt }) => (
              <img key={src} src={src} alt={repeat ? "" : alt} loading="lazy" />
            ))}
          </HospitalMotion>
          <figcaption>Hospital facilities and patient care</figcaption>
        </figure>
      </div>
    </section>
  );
}
