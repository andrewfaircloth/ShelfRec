import Papa from "papaparse";

// Goodreads wraps ISBNs like ="0060590297" to stop spreadsheet apps
// from stripping leading zeros. Strip that wrapper back to a plain string.
function cleanIsbn(value) {
    if (!value) return null;
    const match = value.match(/"?(\d+X?)"?/);
    return match ? match[1] : null;
}

export function parseGoodreadsCsv(csvText) {
    const { data, errors } = Papa.parse(csvText, {
        header: true,
        skipEmptyLines: true,
    });

    if (errors.length) {
        console.warn("CSV parse warnings:", errors);
    }

    return data
        .filter((row) => row["Title"]) // skip malformed/blank rows
        .map((row) => ({
            title: row["Title"]?.trim() || null,
            author: row["Author"]?.trim() || null,
            isbn: cleanIsbn(row["ISBN"]),
            isbn13: cleanIsbn(row["ISBN13"]),
            average_rating: row["Average Rating"] ? parseFloat(row["Average Rating"]) : null,
            my_rating: row["My Rating"] ? parseInt(row["My Rating"], 10) || null : null,
            date_read: row["Date Read"] || null,
            date_added: row["Date Added"] || null,
            shelf: row["Exclusive Shelf"] || null,
            review: row["My Review"] || null,
        }));
}