# FindHome AI

[![Tests](https://github.com/SannidhyaRai/FindHomeAI/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/SannidhyaRai/FindHomeAI/actions/workflows/tests.yml)

**[Open the live app](https://findhome-ai.streamlit.app/)**. It may need a moment to wake up if nobody has used it recently.

An agentic RAG app to help people in India find and evaluate homes. You describe what you want in plain language, and a team of AI agents searches listings, checks the neighbourhood and looks at the finances.

> **Status: early build.** The first version is live: sample Bangalore homes with filters, property cards and a map. The AI agents aren't built yet. See [PLAN.md](PLAN.md) for progress.

## Run it locally

You need Python 3.11 or newer. In PowerShell:

```powershell
git clone https://github.com/SannidhyaRai/FindHomeAI.git
cd FindHomeAI
python -m venv venv
venv\Scripts\python -m pip install -r requirements-dev.txt
venv\Scripts\python -m streamlit run app.py
```

To run the tests: `venv\Scripts\python -m pytest`

## What it will do

- Find homes from requests like *"3BHK under ₹1 crore in Whitefield with good schools"*
- Score neighbourhoods using OpenStreetMap data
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

## Planned tech stack

| Part | Technology |
|---|---|
| App | Python, Streamlit |
| Agents | LangGraph, Google Gemini |
| Search | ChromaDB |
| Maps and places | Folium, OpenStreetMap |
| User data | SQLite locally, Postgres in the live app |
| Tests | pytest, GitHub Actions |

The whole project is designed to run on free tiers.

## About the data

The app currently uses realistic sample listings with invented homes, projects and builders, clearly labelled in the app. Real datasets will be added later, with their source and date shown. Missing information will appear as "Not available" instead of being guessed.

FindHome AI is a portfolio project, not financial or legal advice.

## Project documents

- [PLAN.md](PLAN.md): decisions, agent design and build phases
- [DECISIONS.md](DECISIONS.md): why the main choices were made
- [Blueprint](FindHome-AI-Blueprint.md) and [Implementation Spec](FindHome-AI-Implementation-Spec.md): the original design documents. Where they differ from the plan, the plan is current.
