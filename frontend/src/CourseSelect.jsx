import React, { useEffect, useId, useRef, useState } from "react";
import "./course-select.css";

const normalize = value => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLocaleLowerCase("vi").trim();

export default function CourseSelect({ options, value, onChange, error, "aria-label": label = "Tên khóa học" }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(null);
  const [active, setActive] = useState(-1);
  const input = useRef(null);
  const listId = useId();
  const selected = options.find(option => String(option.id) === String(value));
  const matches = query === null ? options : options.filter(option => normalize(option.name).includes(normalize(query)));
  const activeId = open && matches[active] ? `${listId}-option-${active}` : undefined;

  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView({ block: "nearest" });
  }, [activeId, query]);

  function close() { setOpen(false); setQuery(null); setActive(-1); }
  function choose(option) { onChange(option.id); close(); }
  function keys(event) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      setActive(previous => {
        if (!matches.length) return -1;
        if (!open || previous < 0) return event.key === "ArrowDown" ? 0 : matches.length - 1;
        return (previous + (event.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length;
      });
    } else if (event.key === "Enter" && open) {
      event.preventDefault();
      if (matches[active]) choose(matches[active]);
    } else if (event.key === "Escape" && open) {
      event.preventDefault(); event.stopPropagation(); close();
    }
  }

  return <div className="cm-course-select">
    <input ref={input} role="combobox" aria-label={label} aria-expanded={open}
      aria-controls={open ? listId : undefined} aria-autocomplete="list"
      aria-activedescendant={activeId} aria-required="true" aria-invalid={error ? true : undefined}
      autoComplete="off" placeholder="Chọn khóa học hoặc nhập để tìm…"
      value={query ?? selected?.name ?? ""}
      onFocus={() => setOpen(true)} onClick={() => setOpen(true)} onBlur={close} onKeyDown={keys}
      onChange={event => { setQuery(event.target.value); onChange(""); setOpen(true); setActive(0); }} />
    <button type="button" className="cm-course-select-toggle" aria-label={open ? "Đóng danh sách khóa học" : "Mở danh sách khóa học"}
      aria-expanded={open} onMouseDown={event => event.preventDefault()}
      onClick={event => { event.preventDefault(); event.stopPropagation(); if (open) close(); else { input.current.focus(); setOpen(true); } }}>
      <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="m5 7 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </button>
    {open && <div id={listId} role="listbox" aria-label="Danh sách khóa học" className="cm-course-select-options">
      {matches.map((option, index) => <div key={option.id} id={`${listId}-option-${index}`} role="option"
        aria-selected={String(option.id) === String(value)}
        className={index === active ? "cm-course-select-option active" : "cm-course-select-option"}
        onMouseDown={event => event.preventDefault()} onMouseEnter={() => setActive(index)}
        onClick={event => { event.preventDefault(); event.stopPropagation(); choose(option); }}>
        <span>{option.name}</span>{String(option.id) === String(value) && <span aria-hidden="true">✓</span>}
      </div>)}
      {!matches.length && <div className="cm-course-select-empty" role="status">{options.length ? "Không tìm thấy khóa học phù hợp." : "Chưa có khóa học để chọn."}</div>}
    </div>}
  </div>;
}
