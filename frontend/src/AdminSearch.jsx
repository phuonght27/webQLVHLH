import React from "react";

export default function AdminSearch({ label, placeholder, value, onChange, onSearch, embedded = false }) {
  function submit(event) {
    event.preventDefault();
    onSearch(value.trim());
  }

  const input = <input type="search" aria-label={label} placeholder={placeholder}
    value={value} onChange={event => onChange(event.target.value)}
    onKeyDown={embedded ? event => {
      if (event.key === "Enter" && !event.nativeEvent.isComposing) submit(event);
    } : undefined} />;

  if (embedded) {
    return <div className="sa-search-form" role="search" aria-label={label}>
      {input}
      <button className="primary" type="button" onClick={submit}>Tìm</button>
    </div>;
  }

  return <form className="sa-search-form" role="search" aria-label={label} onSubmit={submit}>
    {input}
    <button className="primary" type="submit">Tìm</button>
  </form>;
}
