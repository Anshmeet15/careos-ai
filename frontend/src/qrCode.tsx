import { useEffect, useState } from "react";
import { toDataURL } from "qrcode";

export function QRCode({ value, label }: { value: string; label: string }) {
  const [image, setImage] = useState("");
  const [failed, fail] = useState(false);
  useEffect(() => {
    let active = true;
    setImage("");
    fail(false);
    toDataURL(value, { width: 220, margin: 2 }).then(
      (url) => { if (active) setImage(url); },
      () => { if (active) fail(true); },
    );
    return () => { active = false; };
  }, [value]);
  if (failed) return <p role="alert">QR unavailable. Use the reference or link below.</p>;
  return image ? <img alt={label} src={image} width={220} height={220} /> : <p role="status">Preparing QR code…</p>;
}
