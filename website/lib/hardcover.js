const HARDCOVER_ENDPOINT = "https://api.hardcover.app/v1/graphql";

export async function searchHardcover(query) {
    const token = process.env.HARDCOVER_API_TOKEN;

    const graphqlQuery = `
    query SearchBooks($q: String!) {
      search(query: $q, query_type: "Book", per_page: 10, page: 1) {
        results
      }
    }
  `;

    const res = await fetch(HARDCOVER_ENDPOINT, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Authorization": token,
            "User-Agent": "book-recommender-app (personal project)",
        },
        body: JSON.stringify({
            query: graphqlQuery,
            variables: { q: query },
        }),
    });

    if (!res.ok) throw new Error("Hardcover lookup failed");
    const json = await res.json();
    if (json.errors) throw new Error(json.errors[0]?.message || "Hardcover GraphQL error");
    return json.data.search.results;
}