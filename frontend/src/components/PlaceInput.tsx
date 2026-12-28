import { useEffect, useId, useRef, useState } from "react";
import { type Place, searchPlaces } from "../lib/api";

interface Props {
  label: string;
  placeholder: string;
  text: string;
  place: Place | null;
  onChange: (text: string, place: Place | null) => void;
}

export function PlaceInput({ label, placeholder, text, place, onChange }: Props) {
  const id = useId();
  const [options, setOptions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = useRef(false);

  useEffect(() => {
    if (!typed.current || place || text.trim().length < 3) return setOptions([]);
    const request = new AbortController();
    const wait = setTimeout(() => {
      searchPlaces(text.trim(), request.signal).then(
        (found) => {
          setOptions(found);
          setActive(-1);
          setOpen(true);
        },
        () => {}, // Submitting the form searches again and reports any problem.
      );
    }, 300);
    return () => {
      clearTimeout(wait);
      request.abort();
    };
  }, [text, place]);

  const choose = (option: Place) => {
    onChange(option.label, option);
    setOpen(false);
  };
  const shown = open && options.length > 0;

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={shown}
        aria-controls={`${id}-list`}
        aria-activedescendant={shown && active >= 0 ? `${id}-${active}` : undefined}
        autoComplete="off"
        required
        placeholder={placeholder}
        value={text}
        onChange={(event) => {
          typed.current = true;
          onChange(event.target.value, null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(event) => {
          if (!shown) return;
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            const step = event.key === "ArrowDown" ? 1 : -1;
            setActive((active + step + options.length) % options.length);
          } else if (event.key === "Enter" && active >= 0) {
            event.preventDefault();
            choose(options[active]);
          } else if (event.key === "Escape") setOpen(false);
        }}
      />
      {shown && (
        <ul id={`${id}-list`} role="listbox">
          {options.map((option, i) => (
            <li
              key={`${option.lat},${option.lon}`}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(event) => {
                event.preventDefault();
                choose(option);
              }}
            >
              {option.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
