import { useId, useRef, useState } from "react";
import { ChevronDown, MapPin, Search } from "lucide-react";
import { citySuggestions } from "./citySearch";

type CityMatch = ReturnType<typeof citySuggestions>[number]["city"];

interface CityChooserProps {
  title: string;
  detail: string;
  choose: (city: CityMatch) => void;
}

export function CityChooser({ title, detail, choose }: CityChooserProps) {
  const listId = useId();
  const field = useRef<HTMLInputElement>(null);
  const [input, setInput] = useState("");
  const [open, setOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);
  const matches = open ? citySuggestions(input) : [];
  const active = highlighted < 0 && matches.length === 1 && matches[0].rank >= 100 ? 0 : highlighted;
  const optionId = (index: number) => listId + "-" + index;

  function close() {
    setOpen(false);
    setHighlighted(-1);
  }

  function select(city: CityMatch) {
    setInput("");
    close();
    choose(city);
  }

  return <>
    <div className="nearby-current-city">
      <h1><button type="button" aria-label={`切换城市，当前${title}`} onClick={() => {
        field.current?.focus();
        setOpen(true);
      }}>{title}<ChevronDown size={15} aria-hidden="true"/></button></h1>
      <p>{detail}</p>
    </div>
    <div className="nearby-city-search">
      <label className="nearby-search-field">
        <Search size={17} aria-hidden="true"/>
        <input ref={field}
          value={input}
          role="combobox"
          aria-label="搜索城市（中文或拼音）"
          aria-controls={listId}
          aria-expanded={open}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? optionId(active) : undefined}
          placeholder="搜索城市（中文或拼音）"
          autoComplete="off"
          spellCheck={false}
          maxLength={80}
          onFocus={() => setOpen(true)}
          onBlur={close}
          onChange={event => { setInput(event.target.value); setHighlighted(-1); setOpen(true); }}
          onKeyDown={event => {
            if (event.nativeEvent.isComposing) return;
            if (event.key === "Escape") { event.stopPropagation(); close(); }
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              const count = citySuggestions(input).length;
              if (count) setHighlighted(active < 0
                ? (event.key === "ArrowDown" ? 0 : count - 1)
                : (active + (event.key === "ArrowDown" ? 1 : count - 1)) % count);
              setOpen(true);
            }
            if (event.key === "Enter" && open && matches[active]) {
              event.preventDefault();
              select(matches[active].city);
            }
          }}
        />
      </label>
      <div className="nearby-city-menu" hidden={!open}>
        <ul id={listId} role="listbox" aria-label="城市候选">
          {matches.map(({ city, district }, i) => <li
            key={city.id} id={optionId(i)} role="option" aria-selected={i === active}
            onMouseDown={event => event.preventDefault()}
            onClick={() => select(city)}
          >
            <MapPin size={16} aria-hidden="true"/>
            <span><strong>{city.name}</strong><small>{city.region} · {city.en}{district ? ` · ${district}` : ""}</small></span>
          </li>)}
        </ul>
        <p>{matches.length ? "选中城市后切换地图和结果。" : "没有找到匹配城市，试试城市全名或拼音。"}</p>
      </div>
    </div>
  </>;
}
