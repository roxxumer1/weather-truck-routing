export const LEVELS = [
  { name: "Low", color: "#3a9468" },
  { name: "Moderate", color: "#e0b000" },
  { name: "High", color: "#ec7014" },
  { name: "Severe", color: "#c4162a" },
  { name: "No Travel", color: "#5a1769" },
] as const;

export const routeLetter = (id: number) => "ABC"[id];

export function duration(minutes: number): string {
  const total = Math.round(minutes);
  return `${Math.floor(total / 60)} h ${String(total % 60).padStart(2, "0")} min`;
}

/** Shows the wall-clock time written in an ISO string, whatever zone the browser is in. */
export function wallClock(iso: string, addHours = 0): string {
  const time = new Date(`${iso.slice(0, 16)}Z`);
  time.setTime(time.getTime() + addHours * 3_600_000);
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
  }).format(time);
}
