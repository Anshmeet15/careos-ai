const paths = {
  ambulance: "M2 7h13v11H2zM15 10h4l3 4v4h-7M6 18a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm12 0a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM8 9v6m-3-3h6M7 7V4h4v3",
  video: "M3 5h12v14H3zM15 10l7-4v12l-7-4",
  menu: "M4 5h16v14H4zM9 5v14",
  home: "M3 11l9-8 9 8M5 10v11h5v-6h4v6h5V10",
  person: "M16 7a4 4 0 1 0-8 0 4 4 0 0 0 8 0ZM3 21v-2a9 7 0 0 1 18 0v2Z",
  people: "M13 7a4 4 0 1 0-8 0 4 4 0 0 0 8 0ZM2 21v-3a7 5 0 0 1 14 0v3ZM16 4a3 3 0 0 1 0 6m3 3a5 4 0 0 1 3 4v2",
  calendar: "M3 5h18v16H3zM7 2v6m10-6v6M3 10h18",
  doctor: "M4 3H2v6a5 5 0 0 0 10 0V3h-2M7 14v3a4 4 0 0 0 8 0v-3m4-2a2 2 0 1 0-4 0 2 2 0 0 0 4 0Z",
  lab: "M9 3h6m-5 0v7L4 20h16l-6-10V3M7 15h10",
  pill: "M4 11l7-7a6 6 0 0 1 9 9l-7 7a6 6 0 0 1-9-9Zm3-3 9 9",
  billing: "M5 4h15M5 9h15M5 4c11 0 11 10 0 10l10 8",
  bed: "M2 4v17m20 0V12a3 3 0 0 0-3-3h-8v7M2 16h20M8 11a2 2 0 1 0-4 0 2 2 0 0 0 4 0Z",
  box: "M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5m-9 5v10",
  bars: "M4 21v-5m8 5V9m8 12V3",
  sparkle: "M10 3c1 5 2 6 7 7-5 1-6 2-7 7-1-5-2-6-7-7 5-1 6-2 7-7Zm9 11v6m-3-3h6",
  search: "M16 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0Zm-2 5 7 7",
  bell: "M4 18h16l-2-4V9A6 6 0 0 0 6 9v5Zm6 3h4",
  chevron: "m6 9 6 6 6-6",
  file: "M4 2h10l6 6v14H4zm10 0v6h6M8 12h8m-8 4h8",
  addPerson: "M13 6a4 4 0 1 0-8 0 4 4 0 0 0 8 0ZM2 21v-3a7 5 0 0 1 14 0v3m3-14v8m-4-4h8",
  mic: "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1m-7 8v4",
  volume: "M3 9h4l6-5v16l-6-5H3zm14-2c4 2 4 8 0 10m2-13c6 4 6 12 0 16",
} as const;

export type IconName = keyof typeof paths;

export function Icon({ name }: { name: IconName }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}
