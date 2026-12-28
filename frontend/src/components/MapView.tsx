import { type CanvasSource, type GeoJSONSource, LngLatBounds, Map as MapLibre, Marker, NavigationControl, Popup, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { useEffect, useRef, useState } from "react";
import type { Plan } from "../lib/api";
import { HeatField } from "../lib/heatfield";
import { LEVELS, routeLetter, wallClock } from "../lib/risk";
import { pointAt, stretches } from "../lib/track";
import { conditions } from "./CheckpointTable";

setWorkerUrl(workerUrl);

const STYLE = import.meta.env.VITE_MAP_STYLE ?? "https://tiles.openfreemap.org/styles/positron";
const UNITED_STATES: [number, number, number, number] = [-125, 24, -66, 50];
const EMPTY = { type: "FeatureCollection" as const, features: [] };

interface Props {
  plan: Plan | null;
  heat: number[][] | null;
  hour: number;
  selected: number;
  active: number | null;
  onSelect: (id: number) => void;
  onActive: (index: number | null) => void;
}

export function MapView({ plan, heat, hour, selected, active, onSelect, onActive }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibre>(null);
  const field = useRef<HeatField>(null);
  const truck = useRef<Marker>(null);
  const popup = useRef<Popup>(null);
  const [ready, setReady] = useState(false);
  const handlers = useRef({ onSelect, onActive });
  handlers.current = { onSelect, onActive };

  useEffect(() => {
    const view = new MapLibre({
      container: box.current!,
      style: STYLE,
      bounds: UNITED_STATES,
      attributionControl: { compact: true, customAttribution: "Weather: Open-Meteo. Routes: OSRM" },
    });
    map.current = view;
    view.addControl(new NavigationControl({ showCompass: false }), "top-right");
    view.on("load", () => {
      view.addSource("routes", { type: "geojson", data: EMPTY });
      view.addSource("stops", { type: "geojson", data: EMPTY });
      const labels = view.getStyle().layers.find((layer) => layer.type === "symbol")?.id;
      const color = ["get", "color"] as unknown as string;
      const chosen = (yes: number, no: number) => ["case", ["get", "selected"], yes, no] as unknown as number;
      const round = { "line-cap": "round", "line-join": "round" } as const;
      view.addLayer({ id: "route-edge", type: "line", source: "routes", layout: round, paint: { "line-color": "#ffffff", "line-width": chosen(11, 6), "line-opacity": chosen(1, 0.85) } }, labels);
      view.addLayer({ id: "route-line", type: "line", source: "routes", layout: round, paint: { "line-color": color, "line-width": chosen(6.5, 3), "line-opacity": chosen(1, 0.9) } }, labels);
      view.addLayer({ id: "route-target", type: "line", source: "routes", paint: { "line-color": "#000", "line-width": 22, "line-opacity": 0 } });
      view.addLayer({ id: "stops", type: "circle", source: "stops", paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 4, 3.5, 8, 7], "circle-color": color, "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.5 } });

      view.on("click", "route-target", (event) => handlers.current.onSelect(event.features![0].properties.route));
      view.on("mousemove", "stops", (event) => handlers.current.onActive(event.features![0].properties.index));
      view.on("mouseleave", "stops", () => handlers.current.onActive(null));
      for (const layer of ["route-target", "stops"]) {
        view.on("mouseenter", layer, () => (view.getCanvas().style.cursor = "pointer"));
        view.on("mouseleave", layer, () => (view.getCanvas().style.cursor = ""));
      }
      setReady(true);
    });
    return () => view.remove();
  }, []);

  // A new trip: frame it and prepare the heatmap image.
  useEffect(() => {
    const view = map.current;
    if (!ready || !view) return;
    if (view.getLayer("heat")) view.removeLayer("heat");
    if (view.getSource("heat")) view.removeSource("heat");
    field.current = null;
    if (!plan) return;
    const bounds = new LngLatBounds();
    for (const route of plan.routes) for (const [lon, lat] of route.track) bounds.extend([lon, lat]);
    view.fitBounds(bounds, { padding: { top: 60, right: 60, bottom: 185, left: 60 }, duration: 600 });
    field.current = new HeatField(plan.corridor, plan.routes);
    view.addSource("heat", { type: "canvas", canvas: field.current.canvas, coordinates: field.current.corners, animate: false });
    view.addLayer({ id: "heat", type: "raster", source: "heat", paint: { "raster-fade-duration": 0, "raster-resampling": "linear" } }, "route-edge");
  }, [ready, plan]);

  // Routes and checkpoints.
  useEffect(() => {
    const view = map.current;
    if (!ready || !view) return;
    const features = (plan?.routes ?? []).flatMap((route) =>
      stretches(route).map(({ level, line }) => ({
        type: "Feature" as const,
        properties: { route: route.id, selected: route.id === selected, color: LEVELS[level].color },
        geometry: { type: "LineString" as const, coordinates: line },
      })),
    );
    features.sort((a, b) => Number(a.properties.selected) - Number(b.properties.selected)); // draw the chosen route last
    view.getSource<GeoJSONSource>("routes")!.setData({ type: "FeatureCollection", features });
    view.getSource<GeoJSONSource>("stops")!.setData({
      type: "FeatureCollection",
      features: (plan?.routes[selected]?.checkpoints ?? []).map((stop, index) => ({
        type: "Feature" as const,
        properties: { index, color: LEVELS[stop.level].color },
        geometry: { type: "Point" as const, coordinates: [stop.lon, stop.lat] },
      })),
    });
  }, [ready, plan, selected]);

  // Route letters, placed where each route is far from the others.
  useEffect(() => {
    const view = map.current;
    if (!ready || !view || !plan) return;
    const markers = plan.routes.map((route) => {
      const spots = [0.35, 0.5, 0.65].map((share) => pointAt(route.track, 2, route.distance_miles * share));
      const gap = ([lon, lat]: [number, number]) =>
        Math.min(...plan.routes.filter((other) => other !== route).flatMap((other) => other.track.map((p) => (p[0] - lon) ** 2 + (p[1] - lat) ** 2)));
      const spot = plan.routes.length > 1 ? spots.reduce((best, next) => (gap(next) > gap(best) ? next : best)) : spots[1];
      const element = document.createElement("button");
      element.type = "button";
      element.className = route.id === selected ? "tag chosen" : "tag";
      element.textContent = routeLetter(route.id);
      element.setAttribute("aria-label", `Select Route ${routeLetter(route.id)}`);
      element.onclick = () => handlers.current.onSelect(route.id);
      return new Marker({ element, offset: [0, -20] }).setLngLat(spot).addTo(view);
    });
    return () => markers.forEach((marker) => marker.remove());
  }, [ready, plan, selected]);

  // The slider: repaint the heatmap and move the truck.
  useEffect(() => {
    const view = map.current;
    if (!ready || !view) return;
    const source = view.getSource<CanvasSource>("heat");
    if (field.current && heat && source) {
      field.current.paint(heat, hour);
      source.play(); // playing then pausing uploads the canvas exactly once
      source.pause();
      view.triggerRepaint();
    }
    const route = plan?.routes[selected];
    if (!route) {
      truck.current?.remove();
      truck.current = null;
      return;
    }
    if (!truck.current) {
      const element = document.createElement("div");
      element.className = "truck";
      element.innerHTML =
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M2 6h12v10H9.8a2.5 2.5 0 0 0-4.6 0H2zm13 3h3.6L22 12.4V16h-1.2a2.5 2.5 0 0 0-4.6 0H15z"/><circle cx="7.500" cy="17.200" r="1.800" fill="currentColor"/><circle cx="18.500" cy="17.200" r="1.800" fill="currentColor"/></svg>';
      truck.current = new Marker({ element }).setLngLat([0, 0]).addTo(view);
    }
    truck.current.setLngLat(pointAt(route.track, 3, hour * 60));
  }, [ready, plan, heat, hour, selected]);

  // Details for the checkpoint under the pointer, on the map or in the table.
  useEffect(() => {
    popup.current?.remove();
    const stop = active === null ? undefined : plan?.routes[selected]?.checkpoints[active];
    if (!ready || !stop) return;
    const content = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = `Mile ${Math.round(stop.mile)}: ${LEVELS[stop.level].name}`;
    const detail = document.createElement("div");
    detail.textContent = `${wallClock(stop.eta)} ${stop.zone}`;
    const weather = document.createElement("div");
    weather.textContent = `${conditions(stop)}, gusts ${Math.round(stop.gust_mph)} mph`;
    content.append(title, detail, weather);
    popup.current = new Popup({ closeButton: false, closeOnClick: false, offset: 12, maxWidth: "260px" })
      .setLngLat([stop.lon, stop.lat])
      .setDOMContent(content)
      .addTo(map.current!);
  }, [ready, plan, selected, active]);

  return <div ref={box} className="map" />;
}
