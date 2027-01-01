# FindHome AI: Project Plan

This is the current plan. It builds on two reference documents:

- [Blueprint](FindHome-AI-Blueprint.md): what we are building
- [Implementation Spec](FindHome-AI-Implementation-Spec.md): detailed prompts, function contracts and pseudocode

Where they disagree with this file, this file wins.

**Status:** Phases 1 to 5 finished and live. Phase 6 (Finance agent) in progress: the calculations are done, and the agent is next.

## Decisions

The reasons behind the biggest choices are in [DECISIONS.md](DECISIONS.md).

| Topic | Decision |
|---|---|
| Purpose | Public portfolio project for AI Engineer and SDE roles, no deadline |
| Budget | ₹0, hard limit |
| Listings | Realistic sample data. No scraping and no manual entry |
| Data format | One standard listing format. Each data source gets its own importer |
| Sample data | Real localities and coordinates, prices based on researched ranges, invented project and builder names, always labelled "Sample data" |
| Real data | Optional, not planned for now. If added, its source and date are always shown. If its licence forbids republishing, it stays out of the repo and the live app |
| Missing data | Shown as "Not available", never guessed |
| Area score | Uses only the categories that have data |
| Design | Agentic RAG with five agents working together (see [Agents](#agents)) |
| Calculations | Done in code. Agents decide which tools to use and explain the results, but never do the maths themselves |
| AI use | Target of 1–2 Gemini calls for a simple search. Questions that need the whole team may take about 6–10, with a hard cap per question. Filters keep working when the quota runs out |
| Verdict | BUY/WAIT/AVOID from fixed rules, with the reason shown. "Not available" with fewer than 3 similar listings. One "not financial advice" note under the chat |
| Rent and returns | Left out: rent, rental yield, buy vs rent, price trends and 5-year returns (see [DECISIONS.md](DECISIONS.md)) |
| Access | Anyone can browse. Login is only for saving |
| Comparison links | Open to anyone with the link. They show no personal details |
| User data | SQLite for local development, free hosted Postgres for the live app |

## Agents

| Agent | Job | Tools | Built in |
|---|---|---|---|
| **Coordinator** | Understands the request, assigns work and combines the answers | The other four agents | Phase 7 |
| **Scout** | Finds and ranks homes, and widens the search when there are too few matches | Listing search, filters | Phase 3 |
| **Guide** | Answers questions about RERA, home loans and the buying process, with sources | Document search | Phase 3 |
| **Area Analyst** | Judges a neighbourhood | OpenStreetMap places, area scores | Phase 5 |
| **Finance** | Checks price and affordability, and suggests better-priced similar homes | EMI calculator, loan planner, similar listings, verdict rules | Phase 6 |

**How they work together**

- Each agent chooses its own tools, looks at the results and decides what to do next.
- The Coordinator calls only the agents a question needs, and can send work back. For example, if Finance finds every home overpriced, Scout can search again.
- Agents share results through the LangGraph state.
- The app shows which agents ran and what they did.
- When an agent changes the user's request, such as widening the search area, the answer says so.
- When the call cap is reached, the Coordinator answers with what it has and says what is missing.

**RAG sources:** property listings (Scout) and home-buying documents (Guide), kept in separate ChromaDB collections.

## Phases

A phase is finished when its "Done when" line is true.

### Phase 1: Smallest app

No AI, API key or database.

- [x] Set up the project, dependencies and tests, and check they work on the installed Python version
- [x] Define the standard listing format with validation
- [x] Create about 30 sample listings across 6–8 Bangalore localities, including some with missing details
- [x] Add filters for BHK, price, locality, property type and possession, plus sorting
- [x] Add property cards with lakh/crore prices and a directions link
- [x] Add a map with a pin for each listing
- [x] Show the "Sample data" label
- [x] Test filters, price formatting and validation, including minimum and maximum price used together
- [x] Run the tests automatically on every push with GitHub Actions

**Done when:** the app runs locally, and all tests pass locally and on GitHub.

### Phase 2: Go live

- [x] Deploy to Streamlit Cloud: https://findhome-ai.streamlit.app/
- [x] Keep development-only packages out of the deployed app
- [x] Add the live link and a test status badge to the README

**Done when:** the public link works and survives a restart.

### Phase 3: RAG, Scout and Guide

- [x] Create a Gemini API key and store it in `.env` and Streamlit secrets
- [x] Check the daily free limit in AI Studio: 500 requests a day and 15 a minute on Flash Lite
- [x] Choose currently supported Gemini models: `gemini-3.5-flash-lite` for chat, `gemini-3.1-flash-lite` as backup, `gemini-embedding-2` for search
- [x] Load listings into ChromaDB using Gemini embeddings
- [x] Decide how the live app gets its ChromaDB data: embeddings are saved in the repo and loaded at startup
- [x] Set the AI call cap per question: 4 calls, plus 10 questions per visitor session
- [x] Build the Scout agent: turn plain-language requests into filters, search, rank matches and explain them
- [x] Let Scout widen a search that finds too few matches, and tell the user
- [x] Write home-buying guides in our own words from official sources, and load them into their own collection
- [x] Build the Guide agent, with sources shown in every answer
- [x] Add a chat box, with a simple way to reach Scout or Guide until the Coordinator exists
- [x] Add caching, a backup model and a filters-only fallback
- [x] Log each agent run: steps, AI calls, time taken and errors, without personal details or secrets
- [x] Build an AI test set of about 25 search queries, plus Guide questions with known answers
- [x] Write a script that scores filter accuracy, search quality and whether Guide's sources support its answers. Run it by hand, not on every push, to save quota
- [x] Set target scores before the first full run, and save the results in the repo

| Check | Target | Result |
|---|---|---|
| Scout picks the right filters | 90% | 100% (34 questions). First run: 81% |
| Scout never breaks a limit without saying so | 100% | 100%. First run: 88% |
| The right guide section is in the top 3 results | 90% | 100% (22 questions) |
| Guide's answers are supported by its sources | 90% | 100% (15 questions, judged by a second AI model) |
| Guide declines questions its documents don't cover | 100% | 100% (10 questions) |

These are single runs on small test sets we wrote ourselves, and both agents were improved using the same questions, so expect lower scores on new ones. The AI's answers also vary between runs.

The table shows the main model. The backup model also meets every target: 97%, 100%, 100% and 100% for the two agents. One of its 34 Scout questions timed out and isn't counted.

**Done when:** the AI test set meets its target scores, Guide's test answers match their cited sources, Guide says so when its documents don't cover a question, and running out of quota doesn't break the app.

### Phase 4: Better sample data

Real listings were the original plan. [Decision 11](DECISIONS.md#11-grow-the-sample-data-instead-of-importing-real-listings) explains the change.

- [x] Research typical prices per sq ft and home sizes for each Bangalore locality, and note the sources and dates
- [x] Grow the sample data from 32 to about 120 homes, adding about 4 localities to the current 8
- [x] Vary the budget, BHK, property type and possession, and leave some details missing
- [x] Keep project and builder names invented, and copy nothing from real listings
- [x] Add tests that catch unrealistic homes: sizes that don't suit the BHK, prices outside the locality's range and pins in the wrong place
- [x] Rebuild the search index within the free Gemini limits
- [x] Update the search and Scout test questions, run them again and save the results

| Check, on 120 homes | Target | Main model | Backup model |
|---|---|---|---|
| Scout picks the right filters (40 questions) | 90% | 98% | 97% |
| Scout never breaks a limit without saying so | 100% | 100% | 100% |
| The right home is in the top 3 results (16 searches) | 90% | 100% | Same search |

- **Main model:** one miss. Asked for a pool and gym, Scout said it couldn't filter by them, although it can rank homes by such wishes.
- **Backup model:** one miss, and two questions timed out and aren't counted. It also doesn't widen a search as often as it should.
- **Possible improvement:** a proper amenities filter, so a pool or gym isn't left to the AI.

**Done when:** every sample home passes the realism tests, and search and Scout still meet their Phase 3 targets with the larger set.

### Phase 5: Area Analyst

- [x] Get nearby places from OpenStreetMap, clean them and save them in the repo
- [x] Score schools, healthcare, connectivity (metro, main roads and buses), shopping and green spaces in code
- [x] Look for reliable safety and growth data. None was found for each area, so both are "Not available"
- [x] Build the Area Analyst agent on top of these tools, for areas and for single homes
- [x] Add score breakdowns to the app

**Done when:** known inputs give the expected scores, the agent answers area questions on its own, and an outage shows "Not available".

### Phase 6: Finance agent

**6A: the maths, in code**

- [x] Work out EMIs, and the loan that suits a buyer's down payment and comfortable EMI
- [x] Compare asking prices with similar listings
- [x] Set the rules for the BUY/WAIT/AVOID verdict and give the reasons
- [x] Suggest other homes, so a buyer is never left with only a bad verdict

**6B: the agent**

- [ ] Build the Finance agent on top of these tools, and measure its answers on both models

**6C: show and release**

- [ ] Add an EMI calculator with adjustable loan terms to the app
- [ ] Show verdicts with their reasons and the homes compared

**Rules**

| Topic | Rule |
|---|---|
| Similar homes | Flats in the same locality, within 40% of the size. Villas and plots get no verdict, because each locality has too few |
| Verdict | Compared with the middle price per sq ft of the similar homes: up to 5% above is BUY, up to 15% is WAIT and more is AVOID |
| Suggestions | Up to 3 fairly priced similar homes that cost less, same BHK first. If there are none, the one with the smallest gap, with the gap shown. With no verdict, the closest homes, with no claim about price |
| Loan amount | The price minus the down payment, within RBI's limits |
| Loan length | The shortest one with an EMI the buyer is comfortable with. Finance asks for that EMI, never for a salary |
| Interest rate | The bank decides it, so show a typical range with its source and date |
| Who finds homes | Finance only picks from homes it compared. Scout does every other search |

**Done when:** results match hand calculations, and the agent answers price and loan questions on its own.

### Phase 7: Coordinator and teamwork

- [ ] Build the Coordinator, which chooses the agents for each question
- [ ] Let agents pass results to each other, and let the Coordinator send work back
- [ ] Replace the "ask Scout" messages with real handoffs
- [ ] Enforce the call cap across the whole team
- [ ] Show the steps each agent took
- [ ] Remember earlier results, so "#2" works in follow-up messages
- [ ] Add the comparison page and open links
- [ ] Test agent selection, handoffs, the call cap and several multi-turn conversations
- [ ] Build a single-agent version with the same tools, and run it and the five-agent team on the same questions
- [ ] Publish the comparison of accuracy, AI calls and speed, whichever wins

**Done when:** test questions reach the right agents, at least one test shows work being sent back and redone, the call cap holds, comparison links open without login, and the one-agent vs five-agent results are published.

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
- [ ] Complete the README with a demo GIF, a design diagram, test results, main decisions and limitations

**Done when:** every city passes a full walkthrough.

### Phase 10: Separate API (optional)

Only start this once Phase 9 is finished.

- [ ] Find a free host that suits the API
- [ ] Move search and agent access behind a small FastAPI service
- [ ] Add input checks, rate limits, API tests and documentation
- [ ] Connect the Streamlit app to the API

**Done when:** the live app works through the API, still at ₹0.

## Known problems in the reference documents

Check this list before copying anything from them.

- `gemini-2.0-flash` and `embedding-001` appear to be retired. Confirm on the [Gemini deprecations page](https://ai.google.dev/gemini-api/docs/deprecations).
- The search code drops the maximum price when a minimum is also set.
- The ChromaDB setup never connects the Gemini embeddings.
- The LangGraph design follows mostly fixed routes, so agents can't choose tools or send work back. It also has no Guide agent.
- The Area Analyst and Finance prompts ask the AI to calculate scores and prices. We do that in code.
- Area-only questions also trigger the Finance Agent.
- Nothing extracts property IDs for comparisons, or the locality for area questions.
- "Comparable sales" are really asking prices.
- The Google Maps link uses a text label as a place ID, which is wrong.
- Some example numbers are wrong: Whitefield's score should be 80, and the EMI on the ₹76L home should be about ₹52,800.

## Later

The blueprint's V2 roadmap is out of scope for now, apart from shareable comparison links. That includes the Negotiation Coach and Tour Guide agents. Real listings could be added through an importer if a free, permitted source appears.

Official Karnataka RERA projects are another optional extra. An [open dataset](https://github.com/Vonter/karnataka-rera-projects) covers names, builders, locations and completion dates, but not sale prices. It also contains tax IDs and bank details, which must never enter this repo.
