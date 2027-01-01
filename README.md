# FindHome AI

[![Tests](https://github.com/SannidhyaRai/FindHomeAI/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/SannidhyaRai/FindHomeAI/actions/workflows/tests.yml)

**[Open the live app](https://findhome-ai.streamlit.app/)**. It may need a moment to wake up if nobody has used it recently.

An agentic RAG app to help people in India find and evaluate homes. You describe what you want in plain language, and a team of AI agents searches listings, checks the neighbourhood and looks at the finances.

> **Status: in progress.** Three of the five planned agents work: **Scout** finds homes from a request in plain language, the **Area Analyst** says what a neighbourhood is like, and **Guide** answers home-buying questions with sources. They run on 120 sample homes in 12 Bangalore localities. See [PLAN.md](PLAN.md) for what's next.

## Run it locally

You need Python 3.11 or newer. In PowerShell:

```powershell
git clone https://github.com/SannidhyaRai/FindHomeAI.git
cd FindHomeAI
python -m venv venv
venv\Scripts\python -m pip install -r requirements-dev.txt
venv\Scripts\python -m streamlit run app.py
```

The filters and map work straight away. To use the agents, copy `.env.example` to `.env` and add a free [Gemini API key](https://aistudio.google.com/apikey).

To run the tests: `venv\Scripts\python -m pytest`

## What works today

- **Scout** turns *"2 BHK under ₹75 lakh, somewhere quiet"* into a search. If too few homes fit, it widens the search a little and says exactly what it changed.
- **Area Analyst** answers *"Whitefield or HSR Layout if I don't have a car?"* using scores for schools, healthcare, connectivity, shopping and green spaces in 12 areas. It also finds the schools, hospitals, metro stations and shops nearest to any home in the app. Each answer opens up to show the scores and the reasons behind them. Anything without reliable data, such as safety, shows "Not available".
- **Guide** answers questions about RERA, home loans, taxes and registration from 8 short guides based on official sources. If they don't cover something, it says so.
- **Filters, cards and a map**, which keep working when the AI doesn't.

### How the answers are kept honest

- Code compares Scout's search with the BHK, prices and localities the user typed, and reports every change it makes.
- Guide's answers must cite a guide section, and figures that aren't in the cited sections or the question are rejected.
- The Area Analyst's figures must belong to the area they describe, and it can only name places from the map data. If its answer keeps failing, the app shows a summary written by code.
- If the main AI model is busy, a backup takes over. Each question can use at most 4 AI calls.

### Test results

| Check | Target | Main model | Backup model |
|---|---|---|---|
| Scout picks the right filters (40 questions) | 90% | 98% | 97% |
| Scout never breaks a limit without saying so | 100% | 100% | 100% |
| Area Analyst's answers are supported by its data (39 questions) | 90% | 100% | 95% |
| Area Analyst declines what it has no data for (13 questions) | 100% | 100% | 100% |
| Guide's answers are supported by its sources (15 questions) | 90% | 100% | 100% |
| Guide declines what its guides don't cover (10 questions) | 100% | 100% | 100% |

Search finds a right answer in its top 3 results for all 22 guide questions and all 16 home searches (target 90%). Two of the backup model's Scout questions timed out and aren't counted.

These are small test sets that we wrote ourselves, and the agents were improved using the same questions, so expect lower scores on new ones. The questions, answers and scoring scripts are in [evals/](evals/).

## What it will do when finished

- Find homes from requests like *"3BHK under ₹1 crore in Whitefield with good schools"*
- Show each neighbourhood's score, with the reasons behind it
- Calculate EMIs and compare asking prices with similar listings
- Answer questions about RERA, home loans and the buying process, with sources
- Show results as cards and on a map, with side-by-side comparisons

Planned cities: Bangalore first, then New Delhi, Hyderabad and Noida.

## How it will work

```mermaid
flowchart TD
    User([User]) <--> Coordinator
    Coordinator <--> Scout[Scout: finds homes]
    Coordinator <--> Area[Area Analyst: checks neighbourhoods]
    Coordinator <--> Finance[Finance: checks price and affordability]
    Coordinator <--> Guide[Guide: answers buying questions]
    Scout --> Listings[(Listings)]
    Guide --> Docs[(Home-buying documents)]
    Area --> OSM[OpenStreetMap]
    Finance --> Calc[Calculators and similar listings]
```

The Coordinator calls only the agents a question needs, and can send work back if the results aren't good enough. Agents decide which tools to use, but all calculations are done in tested code, not by the AI.

## Tech stack

| Part | Technology |
|---|---|
| App | Python, Streamlit |
| Agents | LangGraph, Google Gemini |
| Search | ChromaDB |
| Maps | Folium, OpenStreetMap |
| User data (planned) | SQLite locally, Postgres in the live app |
| Tests | pytest, GitHub Actions |

The whole project is designed to run on free tiers.

## About the data

The app uses 120 realistic sample listings with invented homes, projects and builders, clearly labelled in the app. Prices follow [researched ranges](data/sample/bangalore_prices.json) for each locality, and tests check every home's price, size and map pin. Real listings may be added later if a free, permitted source appears, with their source and date shown. Missing information will appear as "Not available" instead of being guessed.

Nearby places in [data/places/](data/places/) are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), cleaned by our own importer and available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). They are used for neighbourhood scores.

FindHome AI is a portfolio project, not financial or legal advice.

## Project documents

- [PLAN.md](PLAN.md): decisions, agent design and build phases
- [DECISIONS.md](DECISIONS.md): why the main choices were made
- [Blueprint](FindHome-AI-Blueprint.md) and [Implementation Spec](FindHome-AI-Implementation-Spec.md): the original design documents. Where they differ from the plan, the plan is current.
