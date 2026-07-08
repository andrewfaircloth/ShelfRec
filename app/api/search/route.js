import { searchHardcover } from "../../../lib/hardcover";

export async function GET(request) {
    const { searchParams } = new URL(request.url);
    const q = searchParams.get("q");
    if (!q) return Response.json({ error: "Missing query" }, { status: 400 });

    try {
        const results = await searchHardcover(q);
        return Response.json({ results });
    } catch (err) {
        return Response.json({ error: err.message }, { status: 500 });
    }
}