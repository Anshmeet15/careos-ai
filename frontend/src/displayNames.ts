const facilityNames = new Map([
  ["Synthetic Demo Hospital", "CareOS Hospital"],
  ["Demo Main Facility", "Main Facility"],
  ["Demo Satellite Facility", "Satellite Facility"],
]);

export function facilityDisplayName(name: string) {
  return facilityNames.get(name) ?? name;
}

export function staffDisplayName(username: string) {
  return username === "synthetic-demo" ? "Hospital staff" : username;
}

export function patientDisplayName(name: string) {
  return name === "Synthetic Portal Demo" ? "Sample portal patient" : name;
}
