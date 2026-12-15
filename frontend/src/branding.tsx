import careosMarkUrl from "./branding/careos-mark.png";
import careosLogoUrl from "./branding/careos-logo.png";
import "./branding.css";

export { careosMarkUrl };

export function CareOSMark({ onDark = false }: { onDark?: boolean }) {
  return <img className="careos-mark" data-on-dark={onDark || undefined} src={careosMarkUrl} alt="" />;
}

export function CareOSLogo() {
  return <img className="careos-logo" src={careosLogoUrl} alt="CareOS Health Care" />;
}
