import { parseGoodreadsCsv } from "../../../lib/parseGoodreadsCsv";
import { supabaseAdmin } from "../../../lib/supabaseAdmin";

export async function POST(request) {
    const formData = await request.formData();
    const file = formData.get("file");
    if (!file) return Response.json({ error: "No file uploaded" }, { status: 400 });

    const csvText = await file.text();
    const rows = parseGoodreadsCsv(csvText);

    let inserted = 0;
    let skipped = 0;
    const errors = [];

    for (const row of rows) {
        const { data: book, error: bookError } = await supabaseAdmin
            .from("books")
            .insert({
                title: row.title,
                author: row.author,
                isbn: row.isbn,
                isbn13: row.isbn13,
                average_rating: row.average_rating,
            })
            .select()
            .single();

        if (bookError) {
            console.error("books insert error:", bookError);
            errors.push({ row: row.title, stage: "books", message: bookError.message });
            skipped++;
            continue;
        }

        const { error: userBookError } = await supabaseAdmin.from("user_books").insert({
            book_id: book.id,
            my_rating: row.my_rating,
            date_read: row.date_read,
            date_added: row.date_added,
            shelf: row.shelf,
            review: row.review,
        });

        if (userBookError) {
            console.error("user_books insert error:", userBookError);
            errors.push({ row: row.title, stage: "user_books", message: userBookError.message });
            skipped++;
            continue;
        }

        inserted++;
    }

    return Response.json({ inserted, skipped, total: rows.length, errors });
}