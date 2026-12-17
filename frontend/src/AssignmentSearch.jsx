import React from "react";
import "./assignment-search.css";

function SearchIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true" focusable="false"><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4.5 4.5" /></svg>;
}

export default function AssignmentSearch({ value, onChange, onSearch, label = "Từ khóa tìm kiếm bài tập", placeholder = "Nhập từ khóa tìm kiếm", withinForm = false }) {
  const Container = withinForm ? "div" : "form";
  function submit(event) {
    event.preventDefault();
    onSearch(value.trim());
  }
  return <Container className="assignment-search" role="search" aria-label={label} onSubmit={withinForm ? undefined : submit}>
    <div className="assignment-search-input">
      <SearchIcon />
      <input type="search" aria-label={label} placeholder={placeholder} value={value} onChange={event => onChange(event.target.value)}
        onKeyDown={withinForm ? event => { if (event.key === "Enter" && !event.nativeEvent.isComposing) submit(event); } : undefined} />
    </div>
    <button type={withinForm ? "button" : "submit"} onClick={withinForm ? submit : undefined} className="assignment-search-submit"><SearchIcon /><span>Tìm kiếm</span></button>
  </Container>;
}
