# FindHome AI: Project Plan

This is the current plan. It builds on two reference documents:

- [Blueprint](FindHome-AI-Blueprint.md): what we are building
- [Implementation Spec](FindHome-AI-Implementation-Spec.md): detailed prompts, function contracts and pseudocode

Where they disagree with this file, this file wins.

**Status:** Phase 1 not started.

## Decisions

| Topic | Decision |
|---|---|
| Purpose | Public portfolio project, no deadline |
| Budget | ₹0, hard limit |
| Listings | Realistic sample data first, then a real dataset. No scraping and no manual entry |
| Data format | One standard listing format. Each data source gets its own importer |
| Sample data | Real localities and coordinates, realistic prices, invented project and builder names, always labelled "Sample data" |
| Real data | May not be current, so the dataset's date is always shown. If its licence forbids republishing, it stays out of the repo and the live app |
| Missing data | Shown as "Not available", never guessed |
| Area score | Uses only the categories that have data |
| Calculations | Done in code. Gemini only interprets requests and explains results |
| AI use | Target of 1–2 Gemini calls per search. Filters keep working when the quota runs out |
| Verdict | BUY/WAIT/AVOID from fixed rules, with the reason shown. "Not available" with fewer than 3 similar listings. Includes a "not financial advice" note |
| Access | Anyone can browse. Login is only for saving |
| Comparison links | Open to anyone with the link. They show no personal details |
| User data | SQLite for local development, free hosted Postgres for the live app |

## Phases

A phase is finished when its "Done when" line is true.

### Phase 1: Smallest app

No AI, API key or database.

- [ ] Set up the project, dependencies and tests, and check they work on the installed Python version
- [ ] Define the standard listing format with validation
- [ ] Create about 30 sample listings across 6–8 Bangalore localities, including some with missing details
- [ ] Add filters for BHK, price, locality, property type and possession, plus sorting
- [ ] Add property cards with lakh/crore prices and a directions link
- [ ] Add a map with a pin for each listing
- [ ] Show the "Sample data" label
- [ ] Test filters, price formatting and validation, including minimum and maximum price used together

**Done when:** the app runs locally and all tests pass.

### Phase 2: Go live

- [ ] Deploy to Streamlit Cloud
- [ ] Keep development-only packages out of the deployed app
- [ ] Add the live link to a short README

**Done when:** the public link works and survives a restart.

### Phase 3: Chat search

- [ ] Create a Gemini API key and store it in `.env` and Streamlit secrets
- [ ] Check the daily free limit in AI Studio
- [ ] Choose currently supported Gemini chat and embedding models
- [ ] Load listings into ChromaDB using Gemini embeddings
- [ ] Decide how the live app gets its ChromaDB data (rebuilt at startup or committed to the repo)
- [ ] Turn plain-language requests into filters
- [ ] Rank matches and explain them
- [ ] Add caching, retries and a filters-only fallback

**Done when:** about 25 test queries produce the right filters, and running out of quota doesn't break the app.

### Phase 4: Real data

- [ ] Choose one dataset for one city and check its licence
- [ ] Build its importer
- [ ] Clean prices, areas and localities, and remove duplicates
- [ ] Add missing coordinates, marking locality-level ones as approximate
- [ ] Show the source and date in the app

**Done when:** 20 imported listings match the source.

### Phase 5: Area scores

- [ ] Get nearby places from OpenStreetMap, with caching
- [ ] Score schools, healthcare, transit, shopping and green spaces in code
- [ ] Look for reliable safety and growth data, and show "Not available" if there is none
- [ ] Add score breakdowns to the app

**Done when:** known inputs give the expected scores, and an outage shows "Not available".

### Phase 6: Finance

- [ ] Add an EMI calculator with adjustable loan terms
- [ ] Compare asking prices with similar listings
- [ ] Set the rules for the BUY/WAIT/AVOID verdict and show the reasons
- [ ] Add rental yield, price trend, 5-year ROI and buy vs rent where real data exists

**Done when:** results match hand calculations.

### Phase 7: Full chat

- [ ] Build the LangGraph coordinator and routes
- [ ] Remember earlier results, so "#2" works in follow-up messages
- [ ] Add the comparison page and open links
- [ ] Test every route and several multi-turn conversations

**Done when:** every route passes its tests, and comparison links open without login.

### Phase 8: Accounts

- [ ] Choose a free Postgres host after checking its current limits (Neon is the first choice)
- [ ] Set up the database for SQLite and Postgres
- [ ] Add email signup, login and logout
- [ ] Decide how login should survive a page refresh
- [ ] Add favourites and search history
- [ ] Move saved comparisons to the hosted database

**Done when:** data survives a redeploy, and users can't see each other's data.

### Phase 9: Finish

- [ ] Add New Delhi, Hyderabad and Noida
- [ ] Add Google login (optional)
- [ ] Polish the design and error messages
- [ ] Complete the README with a demo GIF

**Done when:** every city passes a full walkthrough.

## Known problems in the reference documents

Check this list before copying anything from them.

- `gemini-2.0-flash` and `embedding-001` appear to be retired. Confirm on the [Gemini deprecations page](https://ai.google.dev/gemini-api/docs/deprecations).
- The search code drops the maximum price when a minimum is also set.
- The ChromaDB setup never connects the Gemini embeddings.
- Area-only questions also trigger the Finance Agent.
- Nothing extracts property IDs for comparisons, or the locality for area questions.
- "Comparable sales" are really asking prices.
- The Google Maps link uses a text label as a place ID, which is wrong.
- Some example numbers are wrong: Whitefield's score should be 80, and the EMI on the ₹76L home should be about ₹52,800.

## Later

The blueprint's V2 roadmap is out of scope for now, apart from shareable comparison links. Current listings could be added through a new importer if a free, permitted source appears.
