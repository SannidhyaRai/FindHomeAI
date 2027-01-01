# Decisions

Why FindHome AI is built the way it is. This file covers only big choices that had real alternatives. For a quick list of everything decided, see [PLAN.md](PLAN.md#decisions).

If a decision changes, mark the old entry as replaced and add a new one, so the history stays visible.

## 1. Use sample data and datasets instead of scraping

**Date:** 2026-12-24 | **Status:** Partly replaced by decision 11. We still don't scrape, but no longer plan to import a dataset

- **Options:** scrape property sites such as 99acres, enter listings by hand, use a public dataset, or create sample data
- **Chose:** realistic sample data first, then a public dataset
- **Why:** Scraping may break the sites' terms, can be blocked at any time and needs constant upkeep. Entering listings by hand takes too much time. Sample data lets us build and test the app straight away.
- **Downside:** Listings won't be current, and a dataset's licence may stop us from publishing it.
- **Look at this again if:** a free, permitted source of current listings appears.

## 2. Use five agents, and test them against one

**Date:** 2026-12-24 | **Status:** Accepted, to be tested in Phase 7

- **Options:** fixed steps in code, one agent with every tool, or a team of specialist agents
- **Chose:** a Coordinator with four specialists: Scout, Area Analyst, Finance and Guide
- **Why:** Each agent has a clear job and a small set of tools, so it can be built and tested on its own. The Coordinator can also send work back when the results aren't good enough. Building a multi-agent system is one of the project's goals too.
- **Downside:** More AI calls, slower answers and more that can go wrong. One agent might do just as well.
- **Look at this again if:** the Phase 7 comparison shows that a single agent is as good or better.

## 3. Do calculations in code, not with AI

**Date:** 2026-12-24 | **Status:** Accepted

- **Options:** let the AI work out scores, EMIs and verdicts, as the original spec suggests, or calculate them in code
- **Chose:** code does the calculations. Agents decide when to use them and explain the results
- **Why:** AI models can get sums wrong and give different answers to the same question. Code gives the same result every time, can be tested and uses no AI quota.
- **Downside:** We have to write and maintain the rules ourselves, and fixed rules can miss unusual cases.
- **Look at this again if:** the fixed rules often give results that don't make sense.

## 4. Use SQLite locally and Postgres in the live app

**Date:** 2026-12-24 | **Status:** Accepted, host to be chosen in Phase 8

- **Options:** SQLite everywhere, Postgres everywhere, or one for each place
- **Chose:** SQLite for development and a free hosted Postgres database for the live app
- **Why:** Files saved on Streamlit Cloud can be lost when the app restarts, which would delete accounts and favourites. A hosted database keeps them safe. SQLite needs no setup and works offline, which suits development.
- **Downside:** The two databases behave slightly differently, so we need to test on both.
- **Look at this again if:** those differences cause bugs. We would then use Postgres everywhere.

## 5. Start with Streamlit, and add an API later if it's useful

**Date:** 2026-12-24 | **Status:** Accepted

- **Options:** Streamlit only, or a separate frontend with a FastAPI backend from the start
- **Chose:** Streamlit first, with a FastAPI service as an optional last phase
- **Why:** Streamlit lets us build the whole app in Python and host it for free, so more time goes into the agents and search. Keeping the main logic separate from the Streamlit code makes it easier to add an API later.
- **Downside:** Less control over the design, and less backend work to show until the API exists.
- **Look at this again if:** Streamlit gets in the way of a feature we need, or Phase 9 is finished.

## 6. Write our own home-buying guides

**Date:** 2026-12-25 | **Status:** Accepted

- **Options:** copy government FAQs, use articles from property sites, or write short guides ourselves
- **Chose:** our own short guides, based on laws and official pages, with a link to every source
- **Why:** We couldn't confirm that we may republish the government FAQs, and property sites often disagreed or were out of date. Short sections also work better for search.
- **Downside:** We have to keep the guides up to date, and they cover only a few topics.
- **Look at this again if:** we find official documents with a clear licence to reuse them.

## 7. Save embeddings in the repo

**Date:** 2026-12-25 | **Status:** Accepted

- **Options:** create embeddings each time the app starts, commit a ChromaDB database, or commit only the embeddings
- **Chose:** a small file of embeddings, loaded into an in-memory ChromaDB at startup
- **Why:** Restarting the app uses none of the free Gemini quota. The file also records which text each embedding came from, so a test fails if the text changes and the embedding doesn't.
- **Downside:** We must rebuild the file after editing listings or guides, and its changes can't be read in Git.
- **Look at this again if:** we have too many listings to keep in memory or in the repo.

## 8. Let code check and report what Scout does

**Date:** 2026-12-25 | **Status:** Accepted

- **Options:** rely on instructions to the AI, or add checks in code around it
- **Chose:** code checks. Scout can loosen a request only through a separate tool, which has limits and records every change. Code also compares Scout's search with the BHK, prices and localities the user typed
- **Why:** In our first full test, instructions alone gave the right filters 81% of the time. Scout sometimes dropped a limit or changed a budget, and its answer didn't always say so.
- **Downside:** The checks understand only clear cases, such as "2 BHK" or "80 lakh", and a correction uses one more AI call.
- **Look at this again if:** a better free model makes the checks unnecessary, or they start blocking correct searches.

## 9. Never show an answer without a source

**Date:** 2026-12-25 | **Status:** Accepted

- **Options:** ask the AI to cite its sources and trust it, have a second AI check every answer, or check citations in code
- **Chose:** code checks. Every answer must cite guide sections that Guide actually found, and every figure must appear in those sections or in the question. An answer that fails is sent back. If it still fails, the app shows the guide's own words, or says the guides don't cover it
- **Why:** A wrong tax rate or legal rule could cost a buyer real money. Code checks are free and instant, while a second AI would use more quota on every question. We use a second AI only when testing.
- **Downside:** Code catches missing sources and made-up figures, but not a rule that is reworded wrongly. Guide also can't work out amounts, such as 2% of ₹80 lakh.
- **Look at this again if:** testing finds wrong answers that pass the checks, or Finance (Phase 6) can do the sums for Guide.

## 10. Use a second free model as the backup

**Date:** 2026-12-25 | **Status:** Accepted

- **Options:** show an error when Gemini is busy, retry the same model, or switch to another model
- **Chose:** switch to `gemini-3.1-flash-lite`, and skip a failed model for 30 seconds, or an hour if its daily quota is used up
- **Why:** Google's free service was sometimes too busy, both in our tests and in real use. Another model has its own free quota, so it also helps when the first one runs out. Retrying the same busy model wastes calls.
- **Downside:** Answers can differ between models, so both have to pass the same tests. Search has no backup, because embeddings from different models can't be compared. If it fails, Scout sorts by price and Guide can't answer.
- **Look at this again if:** the backup stops meeting the targets, or Google changes the free limits.

## 11. Grow the sample data instead of importing real listings

**Date:** 2026-12-28 | **Status:** Accepted

- **Options:** import a public dataset, scrape property sites, import official RERA projects, or create more sample homes
- **Chose:** about 120 sample homes in Bangalore, with prices based on researched ranges for each locality
- **Why:** We compared more than 20 datasets and found none that was recent, had prices and was clearly allowed to be republished. The recent ones with prices were scraped from property sites or had unclear sources, whatever their licence label said. The clearest licence was on data from around 2018. RERA data is official and recent, but has no sale prices. This is a portfolio project, so it needs good test data more than real homes for sale. More homes also make the search tests harder and more useful.
- **Downside:** Nobody can buy these homes, and the prices are only as good as our research. We must keep labelling them clearly.
- **Look at this again if:** a free, permitted source of recent listings with prices appears, or the app is meant for real buyers.

## 12. Save OpenStreetMap places in the repo, and score only what we can count

**Date:** 2026-12-30 | **Status:** Accepted

- **Options:** ask OpenStreetMap on every visit, or save a cleaned copy. For safety and growth: estimate them, use news and property sites, or leave them out
- **Chose:** a saved copy, refreshed by running a script now and then. Each area is scored from its centre on schools, healthcare, connectivity (metro, ring roads and highways, and buses), shopping and green spaces. Safety and growth are "Not available" and don't affect the overall score. A single home gets distances from its own map pin, but no score, because the homes are invented
- **Why:** A saved copy is fast, works when OpenStreetMap is down, and gives the same score every time, so it can be tested. It also let us clean the data: about a third of the raw entries were duplicates, private, too small, unnamed or tagged wrongly, such as dental clinics marked as hospitals. We found no price growth figures for each area, and no recent crime figures we could confirm for each area. Raw crime counts would also make busy areas look unsafe.
- **Downside:** The places slowly go out of date. Volunteers map some areas in more detail than others, so a low score can mean missing map data. Scores count places and don't judge how good they are. Distances are straight lines, and traffic isn't included.
- **Look at this again if:** reliable safety or growth figures for each area appear, or the app covers areas that aren't chosen in advance.

## 13. Finance answers two questions, and leaves out rent and returns

**Date:** 2027-01-01 | **Status:** Accepted

- **Options:** include everything in the blueprint (rental yield, price trends, 5-year returns, buy vs rent), or only what we can work out from data we have
- **Chose:** only "Can I afford it?" and "Is the price fair?"
- **Why:** Rent and returns need reliable rents and price growth for each area. We found no growth figures in Phase 5, and estimates on top of invented homes would look more certain than they are.
- **Downside:** Buyers who want to invest or rent the home out get no help with that.
- **Look at this again if:** we find free, reliable rents or price growth for each area, or the app gets real listings.

## 14. Judge a price only against similar homes, and always suggest another

**Date:** 2027-01-01 | **Status:** Accepted

- **Options:** compare with researched area prices or with similar homes in the app. Count homes as similar within 25% or 40% of the size
- **Chose:** the middle price per sq ft of at least 3 similar flats in the same locality, within 40% of the size. WAIT and AVOID always come with another home to look at, chosen by code
- **Why:** A buyer can look at the homes that were compared, but can't check a researched average. The middle price isn't thrown off by one odd home. At 25%, 50 of the 90 flats with a price and size had too few similar homes. At 40%, only 21 do.
- **Downside:** The homes are invented, so a verdict says nothing about the real market. A wider size range makes homes less alike, and price per sq ft ignores age, floor and amenities. So the app says "priced 17% above similar homes", and never that a home is bad.
- **Look at this again if:** the app gets real listings, or more homes in each area.
