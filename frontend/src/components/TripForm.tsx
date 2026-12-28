import { type FormEvent, useState } from "react";
import { type Place, type PlanRequest, searchPlaces } from "../lib/api";
import { PlaceInput } from "./PlaceInput";

const EXAMPLE = {
  origin: { label: "Chicago, Illinois", lat: 41.8781, lon: -87.6298 },
  destination: { label: "Denver, Colorado", lat: 39.7392, lon: -104.9903 },
};

/** A value for a datetime-local input. Four hours ahead is still in the future anywhere in the lower 48 states. */
function hoursFromNow(hours: number): string {
  const time = new Date(Date.now() + hours * 3_600_000);
  time.setMinutes(0, 0, 0);
  return new Date(time.getTime() - time.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

async function resolve(name: string, text: string, place: Place | null): Promise<Place> {
  if (place) return place;
  const [first] = await searchPlaces(text.trim());
  if (!first) throw new Error(`No place matches the ${name} "${text}". Try a city and state.`);
  return first;
}

interface Props {
  busy: boolean;
  onPlan: (request: PlanRequest) => void;
  onError: (message: string) => void;
}

export function TripForm({ busy, onPlan, onError }: Props) {
  const [origin, setOrigin] = useState<{ text: string; place: Place | null }>({ text: "", place: null });
  const [destination, setDestination] = useState<{ text: string; place: Place | null }>({ text: "", place: null });
  const [departure, setDeparture] = useState(() => hoursFromNow(4));
  const [load, setLoad] = useState("35000");
  const [interval, setInterval] = useState(25);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const [from, to] = await Promise.all([
        resolve("origin", origin.text, origin.place),
        resolve("destination", destination.text, destination.place),
      ]);
      setOrigin({ text: from.label, place: from });
      setDestination({ text: to.label, place: to });
      onPlan({ origin: from, destination: to, departure, load_lb: Number(load), interval_miles: interval });
    } catch (error) {
      onError((error as Error).message);
    }
  };

  return (
    <form onSubmit={submit}>
      <PlaceInput label="Origin" placeholder="City or address" {...origin} onChange={(text, place) => setOrigin({ text, place })} />
      <PlaceInput label="Destination" placeholder="City or address" {...destination} onChange={(text, place) => setDestination({ text, place })} />
      <div className="pair">
        <div className="field">
          <label htmlFor="departure">Departure, origin time</label>
          <input id="departure" type="datetime-local" required value={departure} onChange={(event) => setDeparture(event.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight, lb</label>
          <input id="load" type="number" required min={0} max={80000} step={1} value={load} onChange={(event) => setLoad(event.target.value)} />
        </div>
      </div>
      <fieldset>
        <legend>Check weather every</legend>
        <div className="choices">
          {[10, 25, 50].map((miles) => (
            <label key={miles}>
              <input type="radio" name="interval" checked={interval === miles} onChange={() => setInterval(miles)} />
              <span>{miles} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "Checking routes and weather" : "Compare routes"}
      </button>
      {!origin.text && !destination.text && (
        <button
          type="button"
          className="link"
          onClick={() => {
            setOrigin({ text: EXAMPLE.origin.label, place: EXAMPLE.origin });
            setDestination({ text: EXAMPLE.destination.label, place: EXAMPLE.destination });
          }}
        >
          Fill in Chicago to Denver
        </button>
      )}
    </form>
  );
}
