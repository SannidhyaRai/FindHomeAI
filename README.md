# FindHome AI

An agentic RAG app to help people in India find and evaluate homes. You describe what you want in plain language, and a team of AI agents searches listings, checks the neighbourhood and looks at the finances.

> **Status: planning.** The design is done, but the app isn't built yet. Everything below describes what is planned. See [PLAN.md](PLAN.md) for progress.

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

The first version will use realistic sample listings with invented project names, clearly labelled in the app. Real datasets will be added later, with their source and date shown. Missing information will appear as "Not available" instead of being guessed.

FindHome AI is a portfolio project, not financial or legal advice.

## Project documents

- [PLAN.md](PLAN.md): decisions, agent design and build phases
- [DECISIONS.md](DECISIONS.md): why the main choices were made
- [Blueprint](FindHome-AI-Blueprint.md) and [Implementation Spec](FindHome-AI-Implementation-Spec.md): the original design documents. Where they differ from the plan, the plan is current.
