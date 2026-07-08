"use client";
import { useState } from "react";

export default function Home() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);

  async function handleSearch(e) {
    e.preventDefault();
    const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
    setResults(await res.json());
  }

  return (
    <main style={{ padding: 40 }}>
      <form onSubmit={handleSearch}>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Book title" />
        <button type="submit">Search</button>
      </form>
      <pre>{results && JSON.stringify(results, null, 2)}</pre>
    </main>
  );
}