# FindHome AI

An agentic RAG app that helps people buy homes in New Delhi, Bangalore, Hyderabad and Noida. Five agents work together: Coordinator, Scout, Area Analyst, Finance and Guide. It is a public portfolio project with a hard ₹0 budget.

**Status:** planning only. There is no application code yet, and everything marked *(planned)* does not exist. Update this file as things are built.

## Where to look

- [PLAN.md](PLAN.md): decisions, agent design, phases and progress. Read it first.
- [DECISIONS.md](DECISIONS.md): why the big choices were made. Add an entry when one is made or changed
- [Blueprint](FindHome-AI-Blueprint.md): features and overall design
- [Implementation Spec](FindHome-AI-Implementation-Spec.md): prompts, function contracts and pseudocode

If they disagree, PLAN.md wins. Before using code or model names from the spec, check "Known problems in the reference documents" in PLAN.md.

## Tech stack (all planned)

- **App:** Python 3.11+, Streamlit, hosted on Streamlit Cloud
- **Maps:** Folium with streamlit-folium
- **Agents:** LangGraph with Gemini (free tier)
- **RAG:** ChromaDB, with separate collections for listings and home-buying documents
- **Place data:** OpenStreetMap (Overpass and Nominatim)
- **User data:** SQLite locally, hosted Postgres in the live app
- **Tests:** pytest

## Folder structure

Exists now: the documents above, `README.md`, this file and `.gitignore`.

Planned, with folders created only when a phase needs them:

```
app.py          Streamlit entry point
config/         Settings and constants
data/           Listing format, sample data, importers and Guide's documents
ui/             Pages and components
utils/          Formatting and map links
tests/          pytest tests
rag/            Embeddings, and listing and document search
agents/         The five agents
  tools/        Functions the agents can call
database/       User data storage
auth/           Login and signup
```

## Commands (planned, for PowerShell)

These will not work until Phase 1 creates the files they need.

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # app and development packages
streamlit run app.py
pytest
```

`requirements.txt` will hold only what the live app needs.

## Conventions

**Workflow**
- Work on one phase at a time, and don't start the next until the user says so.
- Tick items in PLAN.md only when they are done and tested.
- Show changes to the user before committing or pushing. Never force push.

**Code**
- Keep calculations, scoring and filtering in plain Python functions with tests, separate from Streamlit code. Never ask the AI to do the maths.
- Agents choose which tools to call. Keep each agent's job and tools separate, as set out in PLAN.md, and test each agent on its own.
- Every agent run must respect the AI call cap.
- Convert every data source to the standard listing format. The rest of the app should not depend on where a listing came from.
- Store prices as whole rupees and areas in square feet. Format them only for display.
- Tests must not call live services. Use mocks or saved responses.

**Data and safety**
- The repo is public. Never commit secrets, user data, or datasets and documents whose licence forbids republishing.
- Show "Not available" for missing data. Never invent it.
- Guide's answers must cite their sources.
- Always label sample data, and show the source and date of real data.
- Don't add anything that costs money.
- Don't build scrapers for property sites.
