# FindHome AI

An agentic RAG app that helps people buy homes in New Delhi, Bangalore, Hyderabad and Noida. Five agents work together: Coordinator, Scout, Area Analyst, Finance and Guide. It is a public portfolio project with a hard ₹0 budget.

**Status:** Phase 1 (sample listings, filters, cards and map), Phase 3 (search, Scout and Guide), Phase 4 (120 sample homes) and Phase 5 (Area Analyst and area scores) are built. Phase 6 is in progress: the loan and price calculations are done, but the Finance agent isn't built and nothing in the app uses them yet. Anything marked *(planned)* does not exist yet. Update this file as things are built.

## Where to look

- [PLAN.md](PLAN.md): decisions, agent design, phases and progress. Read it first.
- [DECISIONS.md](DECISIONS.md): why the big choices were made. Add an entry when one is made or changed
- [Blueprint](FindHome-AI-Blueprint.md): features and overall design
- [Implementation Spec](FindHome-AI-Implementation-Spec.md): prompts, function contracts and pseudocode

If they disagree, PLAN.md wins. Before using code or model names from the spec, check "Known problems in the reference documents" in PLAN.md.

## Tech stack

- **App:** Python 3.11+, Streamlit, Pydantic. Live at https://findhome-ai.streamlit.app/ on Streamlit Cloud, which redeploys on every push to `main`
- **Maps:** Folium with streamlit-folium
- **Agents:** LangGraph with Gemini (free tier). Scout, Guide and the Area Analyst are built; the other two are planned. All AI calls go through `agents/gemini.py`, which handles the call cap and the backup model
- **RAG:** Gemini embeddings and ChromaDB (in memory), with separate collections for listings and home-buying documents
- **Place data:** OpenStreetMap, downloaded with Overpass and saved in the repo. Scored in `utils/area_scores.py`
- **User data** *(planned)*: SQLite locally, hosted Postgres in the live app
- **Tests:** pytest, run on every push by GitHub Actions

## Folder structure

```
app.py          Streamlit entry point
agents/         The agents (Scout, Guide and Area Analyst so far) and what they share
  tools/        Functions the agents can call, and checks on how they use them
config/         Settings and constants
data/           Listing format, loader and sample data
  guides/       Guide's documents. Every section must name its sources
  index/        Saved embeddings (generated, don't edit)
  places/       Cleaned OpenStreetMap places (generated, don't edit)
rag/            Embeddings, and home and guide search
evals/          Test questions and scripts that measure AI quality
ui/components/  Filter panel, property card, map, chat and area scores
utils/          Filtering, formatting, distances, area scores, loans, price checks, saved answers and map links
tests/          pytest tests
```

Planned, with folders created only when a phase needs them. `data/` will also hold importers.

```
database/       User data storage
auth/           Login and signup
```

## Commands (PowerShell)

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # app and development packages
streamlit run app.py
pytest
python -m rag.build_index   # after changing listings or guides (calls Gemini)
python -m data.import_places  # refresh places from OpenStreetMap, also after adding homes (no key needed)
python -m evals.run_search  # measure search quality (calls Gemini)
python -m evals.run_scout   # measure Scout, about 85 AI calls and 7 minutes
python -m evals.run_guide   # measure Guide, about 75 AI calls and 5 minutes
python -m evals.run_areas   # measure the Area Analyst, about 145 AI calls and 9 minutes
```

Add `--backup` to the last three to measure the backup model.

The five Gemini commands need `GOOGLE_API_KEY` in `.env`. Copy `.env.example` to create it.

`requirements.txt` holds only what the live app needs.

## Conventions

**Workflow**
- Work on one phase at a time, and don't start the next until the user says so.
- Tick items in PLAN.md only when they are done and tested.
- Show changes to the user before committing or pushing. Never force push.

**Code**
- Keep calculations, scoring and filtering in plain Python functions with tests, separate from Streamlit code. Never ask the AI to do the maths.
- Agents choose which tools to call. Keep each agent's job and tools separate, as set out in PLAN.md, and test each agent on its own.
- Every agent run must respect the AI call cap, and failed calls count towards it.
- Run agents through `run_agent` in `agents/runs.py`, which saves answers and writes logs. Never log what a visitor typed, or the answer.
- When an agent changes what the user asked for, code must record it and the app must show it. Don't rely on the AI to say so.
- Convert every data source to the standard listing format. The rest of the app should not depend on where a listing came from.
- Store prices as whole rupees and areas in square feet. Format them only for display.
- Tests must not call live services. Use mocks or saved responses.

**Data and safety**
- The repo is public. Never commit secrets, user data, or datasets and documents whose licence forbids republishing.
- Show "Not available" for missing data. Never invent it.
- Guide's answers must cite their sources, and the Area Analyst's figures and place names must come from its tools. Code checks this, and an answer that fails is never shown.
- Always label sample data, and show the source and date of real data.
- Sample homes must pass `tests/test_sample_data.py`. Base prices on `data/sample/bangalore_prices.json`, and never use the name of a real project or builder.
- Loan rates in `data/loan_rates.json` are checked by hand. Take them from the banks' own pages and update the date, especially after RBI changes its repo rate.
- Places come from OpenStreetMap under the ODbL. Always credit it, and keep the licence note in `data/places/`.
- Don't add anything that costs money.
- Don't build scrapers for property sites.
