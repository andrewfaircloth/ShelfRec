# Project Spec: Shelf Scanner & Book Recommender

---

## 1. Summary

Building a web app that lets a user point a camera at a bookshelf, identifies the books on it, and recommends what to read next by combining two signals: public rating data and a similarity score against the user's own reading history.

---

## 2. Objectives

1 Scan a shelf photo and extract book titles
OCR pipeline returns a list of candidate titles from a test photo with >70% correct matches

2 Resolve titles to real book records 
Each extracted title is matched to a canonical book with rating + metadata

3 Import a user's reading history 
User can upload their Goodreads CSV export and it populates their profile

4 Score similarity 
Every scanned book gets a cosine similarity score against the user's taste profile

5 Recommend 
Scanned books are ranked by a combined rating + similarity score and shown to the user

6 Ship for $0 Every service used stays inside its free tier under normal usage

---

## 3. Data sourcing


Book ratings & metadata:  **Google Books API** + **Open Library API** as fallback 

Broader community ratings: **Hardcover API** 

User's reading history: **CSV import.** Goodreads  lets any user export their full library from Account Settings → Import/Export → Export Library. User uploads this file once

---

## 4. Pipeline


1. **Shelf photo capture** — user's camera or file upload, client-side.
2. **OCR text extraction** — runs the image through OCR to pull raw text off spines/covers.
3. **Book matching** — fuzzy-matches OCR output against Google Books / Open Library / Hardcover to resolve real book records.
4. **History & embeddings** — user's imported reading history is embedded and stored, forming a "taste profile."
5. **Recommendation engine** — every matched book is scored against rating + taste-profile similarity and ranked.

*(See the architecture diagram shared earlier in this conversation for the visual version of this flow.)*

---

## 5. Tech stack — and why each tool made the cut


Frontend **Next.js** on **Vercel** == Standard, fast to ship, first-class free hosting  Vercel free tier: 100GB bandwidth/mo — fine for a personal/small project 

OCR **Tesseract.js** == Runs entirely in-browser, zero API cost, no rate limit ever
Vision fallback  **Google Cloud Vision** == Only if Tesseract accuracy is too low on messy spine photos 1,000 units/month free 

Fuzzy matching  **Fuse.js**  OCR text is noisy; need fuzzy, not exact, string matching

Book data **Google Books API**, **Open Library API**, **Hardcover API** ==  Google Books: generous daily quota; Open Library: unlimited/no key; Hardcover: check current published limits before scaling 

Embeddings / similarity **Transformers.js** (`@xenova/transformers`, e.g. `all-MiniLM-L6-v2`) | Generates embeddings client-side or in a free backend —

Database **Supabase** (Postgres + `pgvector`) Free tier bundles DB, auth, storage, and native vector search in one Free tier: 500MB DB, paused after 1 week of inactivity on some plans — check current limits before launch 

---

## 6. Build order

| 1 | Book lookup working (Google Books + Open Library, manual title input, no AI) 
| 2 | CSV import for reading history 
| 3 | OCR on a static test photo 
| 4 | Embeddings + similarity scoring 
| 5 | Combined ranking + UI polish 

---