import React from "react";
import "./filter-controls.css";

export default function FilterButton({ open, onToggle, controls, activeCount = 0, children = "Lọc" }) {
  return <button type="button" className={`filter-toggle${open || activeCount ? " is-active" : ""}`}
    onClick={onToggle} aria-expanded={open} aria-controls={controls}>
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 4h18l-7 8v7l-4 2v-9Z" /></svg>
    <span>{children}{activeCount > 0 ? ` (${activeCount})` : ""}</span>
  </button>;
}
