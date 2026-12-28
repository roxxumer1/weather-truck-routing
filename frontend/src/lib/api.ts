export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface Checkpoint {
  mile: number;
  lat: number;
  lon: number;
  minutes: number;
  eta: string;
  zone: string;
  level: number;
  cause: "wind" | "rain" | "snow";
  load_raised: boolean;
  wind_mph: number;
  gust_mph: number;
  rain_in: number;
  snow_in: number;
}

/** [lon, lat, mile, minutes] */
export type TrackPoint = [number, number, number, number];

export interface Route {
  id: number;
  roads: string[];
  distance_miles: number;
  duration_minutes: number;
  worst_level: number;
  average_risk: number;
  miles_by_level: number[];
  checkpoints: Checkpoint[];
  track: TrackPoint[];
}

export interface Corridor {
  points: [number, number][]; // [lat, lon]
  spacing_miles: number;
  width_miles: number;
}

export interface Plan {
  departure: string;
  departure_utc: string;
  load_lb: number;
  interval_miles: number;
  recommended: number | null;
  reason: string;
  routes: Route[];
  corridor: Corridor;
}

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure: string;
  load_lb: number;
  interval_miles: number;
}

async function call<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      signal,
      ...(body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error("The app could not reach its server. Check your connection and try again.");
  }
  const answer = await response.json().catch(() => null);
  if (!response.ok) throw new Error(answer?.detail ?? "Something in the form is not valid. Check each field and try again.");
  return answer as T;
}

export const searchPlaces = (query: string, signal?: AbortSignal) =>
  call<Place[]>(`/api/places?q=${encodeURIComponent(query)}`, undefined, signal);

export const planTrip = (request: PlanRequest, signal?: AbortSignal) => call<Plan>("/api/plan", request, signal);

export const loadHeatmap = (plan: Plan, signal?: AbortSignal) =>
  call<{ values: number[][] }>(
    "/api/heatmap",
    { points: plan.corridor.points, departure_utc: plan.departure_utc, load_lb: plan.load_lb },
    signal,
  ).then((answer) => answer.values);
