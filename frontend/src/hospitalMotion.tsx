import type { CSSProperties, ReactNode } from "react";

export function HospitalMotion({
  label,
  count,
  children,
}: {
  label: string;
  count: number;
  children: (repeat: boolean) => ReactNode;
}) {
  return (
    <div
      className="hospital-motion"
      role="region"
      aria-label={label}
      tabIndex={0}
    >
      <div
        className={count > 1 ? "hospital-motion-track is-looping" : "hospital-motion-track"}
        style={{ "--motion-duration": `${count * 7}s` } as CSSProperties}
      >
        <div className="hospital-motion-group">{children(false)}</div>
        {count > 1 && (
          <div
            className="hospital-motion-group hospital-motion-repeat"
            aria-hidden="true"
            onMouseDown={(event) => event.preventDefault()}
          >
            {children(true)}
          </div>
        )}
      </div>
    </div>
  );
}
