"use client";
import { useState } from "react";

export default function ImportPage() {
    const [status, setStatus] = useState(null);
    const [loading, setLoading] = useState(false);

    async function handleUpload(e) {
        e.preventDefault();
        const file = e.target.elements.csvFile.files[0];
        if (!file) return;

        setLoading(true);
        const formData = new FormData();
        formData.append("file", file);

        const res = await fetch("/api/import", { method: "POST", body: formData });
        const result = await res.json();
        setStatus(result);
        setLoading(false);
    }

    return (
        <main style={{ padding: 40 }}>
            <h1>Import your Goodreads library</h1>
            <form onSubmit={handleUpload}>
                <input type="file" name="csvFile" accept=".csv" required />
                <button type="submit" disabled={loading}>
                    {loading ? "Importing..." : "Import"}
                </button>
            </form>
            {status && (
                <p>
                    Inserted: {status.inserted} · Skipped: {status.skipped} · Total rows: {status.total}
                </p>
            )}
        </main>
    );
}