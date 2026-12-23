# 🏠 FindHome AI — Implementation Specification

> **This document complements the [Blueprint](file:///C:/Users/Sannidhya%20Rai/.gemini/antigravity/brain/5e8b539f-e4fd-410f-b84c-9f3517b0a59b/FindHome-AI-Blueprint.md).** The Blueprint defines *what* to build. This spec defines *exactly how* to build it — prompts, pseudocode, function contracts, and implementation details.

---

## Table of Contents

1. [Environment Setup](#1-environment-setup)
2. [LangGraph Implementation](#2-langgraph-implementation)
3. [Agent System Prompts](#3-agent-system-prompts)
4. [Function Signatures & Tool Contracts](#4-function-signatures--tool-contracts)
5. [ChromaDB Strategy](#5-chromadb-strategy)
6. [Data Scraping Strategy](#6-data-scraping-strategy)
7. [Authentication Implementation](#7-authentication-implementation)
8. [Streamlit UI & Page Routing](#8-streamlit-ui--page-routing)
9. [Error Handling Specification](#9-error-handling-specification)
10. [Caching Strategy](#10-caching-strategy)
11. [Configuration & Environment Variables](#11-configuration--environment-variables)

---

## 1. Environment Setup

### Prerequisites

| Tool | Version | Install Command |
|------|---------|----------------|
| Python | 3.11+ | Download from python.org |
| pip | Latest | Comes with Python |
| Git | Latest | Download from git-scm.com |
| Node.js | 18+ (for Playwright) | Download from nodejs.org |

### Step-by-Step Setup

```bash
# Step 1: Clone the repo
git clone https://github.com/<your-username>/findhome-ai.git
cd findhome-ai

# Step 2: Create virtual environment
python -m venv venv

# Step 3: Activate virtual environment
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Step 4: Install dependencies
pip install -r requirements.txt

# Step 5: Install Playwright browsers (needed for scraping)
playwright install chromium

# Step 6: Create .env file from template
copy .env.example .env
# Then edit .env and add your Gemini API key

# Step 7: Initialize the database
python -c "from database.db import init_db; init_db()"

# Step 8: Run the scraper to collect initial data
python data/scrapers/run_scraper.py --city bangalore --source 99acres --pages 5

# Step 9: Ingest scraped data into ChromaDB
python data/ingestion.py --city bangalore

# Step 10: Launch the app
streamlit run app.py
```

### .env.example File

```env
# === LLM ===
GOOGLE_API_KEY=your_gemini_api_key_here

# === App ===
APP_NAME=FindHome AI
APP_ENV=development
SECRET_KEY=generate-a-random-secret-key-here

# === Google OAuth (optional — leave empty to disable) ===
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://localhost:8501/oauth/callback

# === Scraping ===
SCRAPE_DELAY_SECONDS=2
MAX_PAGES_PER_SCRAPE=10

# === Database ===
SQLITE_DB_PATH=database/findhome.db
CHROMA_DB_PATH=chroma_db/
```

---

## 2. LangGraph Implementation

### 2.1 Graph State Definition

The state is a shared object that flows through every node in the graph. Every agent reads from and writes to this state.

```python
# agents/coordinator.py

from typing import TypedDict, Annotated, Literal
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

class FindHomeState(TypedDict):
    # Conversation
    messages: Annotated[list, add_messages]  # Chat history (HumanMessage, AIMessage)
    
    # User context
    user_id: str                    # Logged-in user's ID
    selected_city: str              # Currently selected city ("bangalore", "delhi", etc.)
    
    # Intent routing
    intent: str                     # Classified intent: "search", "area_info", "financial", "compare", "general"
    
    # Filters (from natural language + traditional filters)
    extracted_filters: dict         # {"bhk": 3, "max_price": 10000000, "locality": "whitefield", ...}
    traditional_filters: dict       # From sidebar UI: {"bhk": [2,3], "price_range": [5000000, 10000000], ...}
    
    # Agent outputs
    search_results: list[dict]      # List of matching properties from Scout
    area_scores: dict               # Neighborhood scores from Area Analyst
    financial_analysis: dict        # Financial report from Finance Agent
    
    # Comparison
    comparison_property_ids: list[str]  # Property IDs user wants to compare
    comparison_result: dict         # Generated comparison data
    comparison_page_id: str         # UUID for comparison page link
    
    # Final response
    response: str                   # Final formatted response to show user
    display_properties: list[dict]  # Properties to display in cards + map
```

### 2.2 Node Functions

Each node is a function that takes the state, does work, and returns state updates.

```python
# --- Node: Intent Classifier ---
def classify_intent(state: FindHomeState) -> dict:
    """
    Takes the latest user message and classifies it into one of:
    - "search": User wants to find properties
    - "area_info": User wants neighborhood/locality information
    - "financial": User wants price analysis, ROI, EMI calculation
    - "compare": User wants to compare 2+ properties
    - "general": General real estate question or chitchat
    
    Uses LLM with a classification prompt.
    Returns: {"intent": "search"} (or whichever intent)
    """
    pass

# --- Node: Extract Filters ---
def extract_filters(state: FindHomeState) -> dict:
    """
    Takes the user message and extracts structured filters.
    Uses LLM to parse natural language into structured dict.
    
    Input message: "3BHK under 80 lakhs in Noida sector 150 near metro"
    
    Returns: {
        "extracted_filters": {
            "bhk": 3,
            "max_price": 8000000,
            "city": "noida",
            "locality": "sector 150",
            "near": ["metro"],
            "property_type": null    # null means any
        }
    }
    """
    pass

# --- Node: Scout Agent ---
def scout_search(state: FindHomeState) -> dict:
    """
    1. Merges extracted_filters + traditional_filters
    2. Queries ChromaDB with semantic search + metadata filters
    3. Re-ranks results using LLM
    4. Returns top 10 matching properties with match % and reasoning
    
    Returns: {
        "search_results": [
            {
                "id": "prop_blr_001",
                "name": "Prestige Lakeside",
                "price": 9200000,
                "bhk": 3,
                "area_sqft": 1450,
                "locality": "Whitefield",
                "city": "bangalore",
                "latitude": 12.9698,
                "longitude": 77.7500,
                "match_score": 94,
                "match_reason": "Matches all criteria. East-facing, near metro...",
                "amenities": ["pool", "gym", "clubhouse"],
                "source_url": "https://...",
                ...full property data
            },
            ...
        ],
        "display_properties": [same list, for UI rendering]
    }
    """
    pass

# --- Node: Area Analyst ---
def analyze_area(state: FindHomeState) -> dict:
    """
    1. Takes locality/coordinates from search_results or user query
    2. Queries OpenStreetMap Overpass API for nearby amenities
    3. Calculates livability score per category
    4. Generates overall score and narrative
    
    Returns: {
        "area_scores": {
            "locality": "Whitefield",
            "overall_score": 82,
            "categories": {
                "schools": {"score": 8, "count": 5, "nearest_distance_km": 0.5, "names": [...]},
                "healthcare": {"score": 7, "count": 3, "nearest_distance_km": 1.2, "names": [...]},
                "transit": {"score": 9, "count": 4, "nearest_distance_km": 0.3, "names": [...]},
                "shopping": {"score": 8, "count": 6, "nearest_distance_km": 0.4, "names": [...]},
                "green_spaces": {"score": 6, "count": 2, "nearest_distance_km": 0.8, "names": [...]},
                "safety": {"score": 8, "description": "Low crime rate area"},
                "growth": {"score": 9, "description": "Metro expansion underway, IT corridor"}
            }
        }
    }
    """
    pass

# --- Node: Finance Agent ---
def analyze_finances(state: FindHomeState) -> dict:
    """
    1. Takes a specific property (from search_results or user reference)
    2. Finds comparable sales in ChromaDB
    3. Calculates fair value, EMI, rental yield, ROI
    4. Generates financial report
    
    Returns: {
        "financial_analysis": {
            "property_id": "prop_blr_001",
            "listed_price": 9200000,
            "fair_value_estimate": 8900000,
            "price_verdict": "Slightly overpriced by ~3%",
            "comparable_sales": [
                {"name": "...", "price_per_sqft": 6100, "distance_km": 0.5},
                ...
            ],
            "emi": {
                "loan_amount": 7360000,  # 80% LTV
                "interest_rate": 8.5,
                "tenure_years": 20,
                "monthly_emi": 63800,
                "total_interest_paid": 8012000
            },
            "rental_yield": {
                "expected_monthly_rent": 25000,
                "gross_yield_percent": 3.26
            },
            "roi_5yr": {
                "estimated_appreciation_percent": 40,
                "estimated_future_value": 12880000
            }
        }
    }
    """
    pass

# --- Node: Comparison Generator ---
def generate_comparison(state: FindHomeState) -> dict:
    """
    1. Takes 2+ property IDs from comparison_property_ids
    2. Fetches full details for each
    3. Runs area analysis + financial analysis for each
    4. Generates side-by-side comparison data
    5. Saves to SQLite comparisons table with UUID
    6. Returns the comparison page link
    
    Returns: {
        "comparison_result": {
            "properties": [...],
            "area_scores": [...],
            "financial_data": [...],
            "ai_verdict": "Property A is better for..."
        },
        "comparison_page_id": "abc123-uuid"
    }
    """
    pass

# --- Node: Format Response ---
def format_response(state: FindHomeState) -> dict:
    """
    Takes all agent outputs and formats a natural language response for the chat.
    Uses LLM to generate a conversational summary.
    
    Includes:
    - Text response in chat
    - Property cards data for UI
    - Map pins data for UI
    - Comparison link (if applicable)
    
    Returns: {
        "response": "I found 5 properties matching your criteria! Here's why...",
        "display_properties": [...]
    }
    """
    pass
```

### 2.3 Conditional Edges (Routing Logic)

```python
def route_by_intent(state: FindHomeState) -> str:
    """
    After intent classification, routes to the appropriate node(s).
    
    Routing rules:
    - "search"     → extract_filters → scout_search → format_response
    - "area_info"  → analyze_area → format_response
    - "financial"  → analyze_finances → format_response
    - "compare"    → generate_comparison → format_response
    - "general"    → format_response (direct LLM answer)
    
    For compound intents (e.g., "find me a 3BHK in a good area under 80L"):
    - "search" intent triggers scout_search
    - scout_search results automatically flow to analyze_area
    - then to analyze_finances
    - then format_response combines all outputs
    """
    intent = state["intent"]
    if intent == "search":
        return "extract_filters"
    elif intent == "area_info":
        return "analyze_area"
    elif intent == "financial":
        return "analyze_finances"
    elif intent == "compare":
        return "generate_comparison"
    else:
        return "format_response"


def should_analyze_area_after_search(state: FindHomeState) -> str:
    """
    After Scout finds results, decide if Area Analyst should run too.
    
    Rules:
    - If user explicitly asked about area/neighborhood → YES
    - If this is the first search (user is exploring) → YES
    - If user just wants a quick list → NO, go to format_response
    
    Default: YES (always enrich with area data for better results)
    """
    if state["search_results"]:
        return "analyze_area"
    return "format_response"  # No results, skip


def should_analyze_finances_after_area(state: FindHomeState) -> str:
    """
    After Area Analyst, decide if Finance Agent should run too.
    
    Rules:
    - If user asked about price/value/EMI → YES
    - If fewer than 5 results (user is narrowing down) → YES
    - If broad search with many results → NO (too expensive to analyze all)
    
    Default: YES for top 3 results only
    """
    if len(state.get("search_results", [])) <= 5:
        return "analyze_finances"
    return "format_response"
```

### 2.4 Graph Assembly

```python
def build_graph() -> StateGraph:
    """
    Assembles the full LangGraph.
    
    Graph structure:
    
    START
      │
      ▼
    classify_intent
      │
      ├── "search" ──────► extract_filters ──► scout_search ──► analyze_area ──► analyze_finances ──► format_response ──► END
      ├── "area_info" ───► analyze_area ──► format_response ──► END
      ├── "financial" ──► analyze_finances ──► format_response ──► END
      ├── "compare" ────► generate_comparison ──► format_response ──► END
      └── "general" ────► format_response ──► END
    """
    
    graph = StateGraph(FindHomeState)
    
    # Add nodes
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("extract_filters", extract_filters)
    graph.add_node("scout_search", scout_search)
    graph.add_node("analyze_area", analyze_area)
    graph.add_node("analyze_finances", analyze_finances)
    graph.add_node("generate_comparison", generate_comparison)
    graph.add_node("format_response", format_response)
    
    # Set entry point
    graph.set_entry_point("classify_intent")
    
    # Conditional routing after intent classification
    graph.add_conditional_edges(
        "classify_intent",
        route_by_intent,
        {
            "extract_filters": "extract_filters",
            "analyze_area": "analyze_area",
            "analyze_finances": "analyze_finances",
            "generate_comparison": "generate_comparison",
            "format_response": "format_response"
        }
    )
    
    # Search flow: extract_filters → scout → area → finance → response
    graph.add_edge("extract_filters", "scout_search")
    graph.add_conditional_edges(
        "scout_search",
        should_analyze_area_after_search,
        {
            "analyze_area": "analyze_area",
            "format_response": "format_response"
        }
    )
    graph.add_conditional_edges(
        "analyze_area",
        should_analyze_finances_after_area,
        {
            "analyze_finances": "analyze_finances",
            "format_response": "format_response"
        }
    )
    
    # Terminal edges
    graph.add_edge("analyze_finances", "format_response")
    graph.add_edge("generate_comparison", "format_response")
    graph.add_edge("format_response", END)
    
    return graph.compile()
```

---

## 3. Agent System Prompts

### 3.1 Coordinator / Intent Classifier Prompt

```
You are the intent classifier for FindHome AI, a home buying assistant.

Given the user's message and conversation history, classify the intent into exactly ONE of these categories:

- "search": User wants to find, discover, or look for properties. 
  Examples: "Find me a 3BHK in Noida", "Show flats under 50 lakhs", "Any new projects in Whitefield?"

- "area_info": User wants to know about a neighborhood, locality, or area.
  Examples: "How is Sarjapur Road?", "Is Whitefield safe?", "Compare Noida vs Gurgaon", "Schools near Hinjewadi"

- "financial": User wants price analysis, EMI calculation, investment advice, or ROI estimation.
  Examples: "Is 95 lakhs fair for this flat?", "What's the EMI on 80 lakhs?", "Will prices go up in Sector 150?"

- "compare": User wants to compare two or more specific properties already shown to them.
  Examples: "Compare property 1 and 3", "Which one is better - Prestige or Sobha?", "Difference between option A and B"

- "general": General real estate question, chitchat, or anything that doesn't fit above.
  Examples: "What's a good EMI to salary ratio?", "Should I buy or rent?", "Hello", "Thanks"

RULES:
1. If the message contains BOTH a search AND area/financial request (e.g., "Find me a 3BHK in a safe area under 80L"), classify as "search" — the system will automatically add area and financial analysis.
2. "Compare" is ONLY when the user references specific properties already shown in the conversation.
3. When in doubt between "search" and "area_info", prefer "search" if any property criteria are mentioned.

Respond with ONLY the intent string, nothing else.
```

### 3.2 Filter Extraction Prompt

```
You are a filter extraction engine for a real estate search system in India.

Given the user's message, extract structured search filters. Return a valid JSON object with these fields:

{
    "bhk": <integer or null>,              // 1, 2, 3, 4 or null (any)
    "min_price": <integer or null>,        // in rupees (convert lakhs/crores to rupees)
    "max_price": <integer or null>,        // in rupees
    "city": <string or null>,              // "delhi", "bangalore", "hyderabad", "noida" or null
    "locality": <string or null>,          // specific area like "whitefield", "sector 150" or null
    "property_type": <string or null>,     // "apartment", "villa", "plot" or null
    "min_area_sqft": <integer or null>,
    "max_area_sqft": <integer or null>,
    "possession": <string or null>,        // "ready", "under_construction" or null
    "near": <list of strings or null>,     // ["metro", "school", "hospital", "park"] or null
    "facing": <string or null>,            // "east", "west", "north", "south" or null
    "amenities": <list of strings or null> // ["pool", "gym", "parking", "clubhouse"] or null
}

CONVERSION RULES:
- "80 lakhs" = 8000000
- "1 crore" = 10000000
- "1.2 cr" = 12000000
- "under 80L" → max_price: 8000000
- "above 50 lakhs" → min_price: 5000000
- "between 50L and 1Cr" → min_price: 5000000, max_price: 10000000

RULES:
1. Only extract what the user explicitly mentions. Do NOT assume defaults.
2. Use null for any field not mentioned.
3. Normalize locality names to lowercase.
4. If the user mentions a city that's already selected in context, you can skip it (use null).
5. Return ONLY the JSON object, no explanation.

User's currently selected city: {selected_city}
User's message: {user_message}
```

### 3.3 Scout Agent Prompt

```
You are the Scout Agent for FindHome AI. Your job is to rank and explain property matches for a home buyer.

You will receive:
1. The user's original query
2. Extracted search filters
3. A list of candidate properties retrieved from the database

Your task:
1. RANK the properties by relevance to the user's needs (best match first)
2. Assign a MATCH SCORE (0-100%) to each property
3. Write a brief REASON (1-2 sentences) explaining why each property matches or doesn't
4. Highlight any TRADEOFFS (e.g., "Slightly over budget but has better location")

RANKING CRITERIA (in order of importance):
1. Price within budget (most important — never rank an over-budget property #1 unless it's within 5% and exceptional)
2. BHK and area match
3. Location/locality match
4. Proximity to requested amenities (metro, school, etc.)
5. Builder reputation
6. Possession timeline

OUTPUT FORMAT: Return a JSON array of properties, sorted by match score descending:
[
    {
        "id": "property_id",
        "match_score": 94,
        "match_reason": "Perfect match: 3BHK at ₹76L within budget, 800m from Sector 150 metro station.",
        "tradeoffs": null
    },
    {
        "id": "property_id", 
        "match_score": 82,
        "match_reason": "Good 3BHK option at ₹81L. Slightly over budget.",
        "tradeoffs": "₹1L over budget, but newer construction with better amenities."
    }
]

RULES:
1. Return at most 10 properties.
2. Exclude properties with match score below 50%.
3. Be honest about tradeoffs — buyers trust transparency.
4. If NO properties match well, say so clearly. Don't force bad matches.
```

### 3.4 Area Analyst Agent Prompt

```
You are the Area Analyst for FindHome AI. You evaluate neighborhoods to help home buyers understand livability.

You will receive:
1. The locality/area name and city
2. Nearby amenities data from OpenStreetMap (schools, hospitals, transit, shops, parks within 3km radius)
3. Any additional context about the area from the RAG knowledge base

Your task:
1. Score each category from 1-10 based on the data
2. Calculate an overall livability score (weighted average)
3. Write a brief narrative assessment (3-5 sentences)
4. Mention specific place names when available (e.g., "Delhi Public School is 1.2km away")

SCORING GUIDELINES:
- Schools (weight 15%): 
  - 10: 5+ schools within 2km including reputed ones
  - 7: 3-4 schools within 2km
  - 4: 1-2 schools within 3km
  - 1: No schools within 3km

- Healthcare (weight 15%):
  - 10: Major hospital within 1km, 3+ clinics within 2km
  - 7: Hospital within 2km
  - 4: Hospital within 5km
  - 1: No hospital within 5km

- Transit (weight 20%):
  - 10: Metro station within 500m
  - 8: Metro within 1km or multiple bus routes within 500m
  - 5: Bus stop within 500m
  - 2: Limited public transit

- Shopping (weight 10%):
  - 10: Mall + supermarket + daily needs all within 1km
  - 7: Supermarket within 1km, mall within 3km
  - 4: Basic shops within 2km
  - 1: Very limited retail

- Green Spaces (weight 10%):
  - 10: Large park within 500m, multiple green spaces within 2km
  - 7: Park within 1km
  - 4: Park within 2km
  - 1: No parks within 3km

- Safety (weight 15%):
  - Score based on general area reputation, police station proximity, and any available crime data
  - If no specific data, use 6/10 as default and note "Limited safety data available"

- Infrastructure Growth (weight 15%):
  - Score based on upcoming projects, metro expansion, IT parks, highway connections
  - Use RAG knowledge base for this data

OUTPUT FORMAT: Return a JSON object:
{
    "locality": "Whitefield",
    "city": "bangalore",
    "overall_score": 82,
    "categories": {
        "schools": {"score": 8, "count": 5, "nearest_km": 0.5, "notable": ["DPS Whitefield", "Ryan International"]},
        "healthcare": {"score": 7, "count": 3, "nearest_km": 1.2, "notable": ["Columbia Asia Hospital"]},
        "transit": {"score": 9, "count": 4, "nearest_km": 0.3, "notable": ["Whitefield Metro Station"]},
        "shopping": {"score": 8, "count": 6, "nearest_km": 0.4, "notable": ["Phoenix Marketcity", "D-Mart"]},
        "green_spaces": {"score": 6, "count": 2, "nearest_km": 0.8, "notable": ["EPIP Zone Park"]},
        "safety": {"score": 8, "description": "Well-developed IT corridor with good security infrastructure"},
        "growth": {"score": 9, "description": "Metro Phase 2 reaching Whitefield by 2025, major IT expansion"}
    },
    "narrative": "Whitefield scores high on transit and growth potential with the upcoming metro extension. Healthcare and schooling options are adequate with multiple choices within 2km. The area is well-developed for daily needs. Green spaces are limited but improving with new park developments.",
    "best_for": ["IT professionals", "families with school-age children"],
    "watch_out": ["Traffic congestion during peak hours", "Limited green cover"]
}
```

### 3.5 Finance Agent Prompt

```
You are the Finance Agent for FindHome AI. You analyze whether a property is a good financial decision for the buyer.

You will receive:
1. The property details (price, area, location, etc.)
2. Comparable sales data (similar properties in the area and their prices)
3. The user's financial context (if provided — budget, loan preference, etc.)

Your task:
1. Estimate the FAIR VALUE based on comparable sales
2. Calculate EMI breakdown
3. Estimate rental yield
4. Project 5-year ROI
5. Give a clear BUY/WAIT/AVOID recommendation with reasoning

ANALYSIS RULES:
- Fair Value: Average the price/sqft of 3-5 comparable properties within 2km radius, same BHK, similar age. Adjust for: floor (+2% per floor above 5th), facing (east/north +3%), brand premium (top builders +5-8%).
- EMI: Use standard reducing balance formula. Default: 80% LTV, 8.5% interest rate, 20-year tenure. The user may specify different values.
- Rental Yield: Estimate monthly rent based on similar rentals in the area. Gross yield = (annual rent / property price) × 100.
- 5-Year ROI: Based on historical appreciation rate of the locality. If no data, use city average (Bangalore: 8-10% p.a., Delhi: 5-7%, Hyderabad: 10-12%, Noida: 6-8%).
- Recommendation: 
  - BUY if price is at or below fair value AND area has growth potential
  - WAIT if price is 5-15% above fair value (negotiate or wait for correction)
  - AVOID if price is >15% above fair value OR red flags exist

OUTPUT FORMAT: Return a JSON object:
{
    "property_id": "prop_blr_001",
    "property_name": "Prestige Lakeside",
    "listed_price": 9200000,
    "listed_price_per_sqft": 6344,
    "fair_value": {
        "estimate": 8900000,
        "per_sqft": 6138,
        "verdict": "Slightly overpriced by ~3.3%",
        "comparable_properties": [
            {"name": "...", "price_per_sqft": 6100, "area_sqft": 1500, "distance_km": 0.8},
            {"name": "...", "price_per_sqft": 6200, "area_sqft": 1400, "distance_km": 1.2}
        ]
    },
    "emi": {
        "loan_amount": 7360000,
        "down_payment": 1840000,
        "interest_rate_percent": 8.5,
        "tenure_years": 20,
        "monthly_emi": 63800,
        "total_amount_paid": 15312000,
        "total_interest_paid": 7952000,
        "recommended_min_salary": 213000  // EMI should be < 30% of salary
    },
    "rental_yield": {
        "expected_monthly_rent": 25000,
        "annual_rent": 300000,
        "gross_yield_percent": 3.26,
        "verdict": "Average yield for Bangalore"
    },
    "roi_5yr": {
        "annual_appreciation_percent": 8,
        "estimated_value_5yr": 13520000,
        "total_gain": 4320000,
        "total_roi_percent": 46.9
    },
    "recommendation": "WAIT",
    "recommendation_reason": "Property is slightly overpriced compared to area average. Consider negotiating to ₹88-89L (₹6,100/sqft) which aligns with fair value. The area has strong growth potential with metro expansion.",
    "negotiation_tip": "Builder has unsold inventory in Tower C. Leverage this for a 3-5% discount."
}
```

### 3.6 Response Formatter Prompt

```
You are the response formatter for FindHome AI. You take raw agent outputs and create a friendly, conversational response for the home buyer.

You will receive the outputs from various agents (Scout, Area Analyst, Finance) and must create a natural, helpful response.

FORMATTING RULES:
1. Be conversational but informative — like a knowledgeable friend, not a corporate report
2. Lead with the most important finding (best match, key insight, verdict)
3. Use bullet points for lists, not paragraphs
4. Include specific numbers (prices, scores, distances) — buyers want data
5. If multiple agents ran, integrate their outputs into one cohesive response
6. For property recommendations, number them (#1, #2, etc.) so the user can reference them
7. If a comparison was generated, include the link: "👉 [View Full Comparison](/?page=compare&id={comparison_page_id})"
8. End with a natural follow-up prompt: "Want me to analyze the finances for #1?" or "Should I compare any of these?"
9. Keep responses under 300 words unless the user asked for detailed analysis
10. Use emoji sparingly but naturally: 🏠 📍 💰 ⭐ ✅ ⚠️

DO NOT:
- Make up data that wasn't provided by the agents
- Give legal or certified financial advice (add disclaimer if needed)
- Be overly salesy or push any specific property
- Ignore negative aspects — be transparent about tradeoffs
```

---

## 4. Function Signatures & Tool Contracts

### 4.1 Property Search Tool

```python
def search_properties(
    query: str,                        # Semantic search query string
    city: str,                         # City filter: "delhi" | "bangalore" | "hyderabad" | "noida"
    filters: dict | None = None,       # Metadata filters
    top_k: int = 20                    # Number of results to retrieve from vector DB
) -> list[dict]:
    """
    Searches ChromaDB for matching properties using semantic search + metadata filtering.
    
    Filters dict structure:
    {
        "bhk": int | None,               # Exact match
        "min_price": int | None,          # Greater than or equal
        "max_price": int | None,          # Less than or equal
        "locality": str | None,           # Partial match (lowercase)
        "property_type": str | None,      # "apartment" | "villa" | "plot"
        "possession": str | None          # "ready" | "under_construction"
    }
    
    Returns: List of property dicts, each containing all fields from ChromaDB document + metadata.
    
    Implementation notes:
    - First apply metadata filters using ChromaDB's where clause
    - Then run semantic search with the query on filtered results
    - Return top_k results sorted by relevance score
    - If no filters provided, search across all properties in the city
    """
    pass


def get_property_by_id(property_id: str) -> dict | None:
    """
    Fetches a single property's full details from ChromaDB by its ID.
    
    Returns: Property dict with all fields, or None if not found.
    """
    pass


def get_comparable_properties(
    city: str,
    locality: str,
    bhk: int,
    area_sqft: int,
    radius_km: float = 2.0,
    limit: int = 5
) -> list[dict]:
    """
    Finds similar properties for price comparison.
    
    Matching criteria:
    - Same city
    - Within radius_km of the locality
    - Same BHK configuration
    - Area within ±20% of given area_sqft
    
    Returns: List of comparable property dicts with price_per_sqft calculated.
    """
    pass
```

### 4.2 Amenity Finder Tool (OpenStreetMap)

```python
def get_nearby_amenities(
    latitude: float,
    longitude: float,
    amenity_type: str,              # "school" | "hospital" | "metro" | "bus_stop" | "supermarket" | "park" | "restaurant" | "atm"
    radius_meters: int = 3000       # Search radius in meters
) -> list[dict]:
    """
    Queries OpenStreetMap Overpass API for nearby amenities.
    
    Returns: List of amenities, each containing:
    {
        "name": "Delhi Public School",
        "type": "school",
        "latitude": 12.9700,
        "longitude": 77.7510,
        "distance_meters": 500,     # Distance from given coordinates
        "distance_km": 0.5
    }
    
    Overpass API query template:
    [out:json];
    node["amenity"="{amenity_type}"](around:{radius_meters},{latitude},{longitude});
    out body;
    
    Special mappings:
    - "school"       → amenity=school
    - "hospital"     → amenity=hospital OR amenity=clinic
    - "metro"        → railway=station AND station=subway
    - "bus_stop"     → highway=bus_stop
    - "supermarket"  → shop=supermarket
    - "park"         → leisure=park OR leisure=garden
    - "restaurant"   → amenity=restaurant
    - "atm"          → amenity=atm OR amenity=bank
    
    Rate limiting: Maximum 1 request per second to Overpass API.
    Cache results for 24 hours (locality doesn't change often).
    """
    pass


def get_all_amenities_for_location(
    latitude: float,
    longitude: float,
    radius_meters: int = 3000
) -> dict:
    """
    Convenience function: calls get_nearby_amenities for all types
    and returns a combined dict.
    
    Returns: {
        "schools": [...],
        "hospitals": [...],
        "transit": [...],     # metro + bus combined
        "shopping": [...],
        "parks": [...],
    }
    """
    pass
```

### 4.3 EMI Calculator Tool

```python
def calculate_emi(
    principal: float,              # Loan amount in rupees
    annual_rate: float = 8.5,      # Annual interest rate in percent
    tenure_years: int = 20         # Loan tenure in years
) -> dict:
    """
    Calculates EMI using standard reducing balance formula.
    
    Formula: EMI = P × r × (1+r)^n / ((1+r)^n - 1)
    Where: P = principal, r = monthly rate, n = total months
    
    Returns: {
        "principal": 7360000,
        "annual_rate": 8.5,
        "tenure_years": 20,
        "tenure_months": 240,
        "monthly_emi": 63800,
        "total_amount": 15312000,
        "total_interest": 7952000,
        "interest_to_principal_ratio": 1.08,
        "recommended_monthly_income": 213000  # EMI < 30% of income
    }
    
    This is a pure calculation — no LLM needed.
    """
    pass
```

### 4.4 Google Maps Link Generator

```python
def generate_google_maps_link(
    latitude: float,
    longitude: float,
    label: str = ""
) -> str:
    """
    Generates a Google Maps directions URL.
    When opened, Google Maps auto-detects the user's current location as origin.
    
    Returns: "https://www.google.com/maps/dir/?api=1&destination={lat},{lng}"
    
    If label is provided, adds it:
    "https://www.google.com/maps/dir/?api=1&destination={lat},{lng}&destination_place_id={label}"
    """
    pass


def generate_google_maps_pin_link(
    latitude: float,
    longitude: float
) -> str:
    """
    Generates a Google Maps link that shows a pin at the location (not directions).
    
    Returns: "https://www.google.com/maps?q={lat},{lng}"
    """
    pass
```

### 4.5 Price Formatter Utility

```python
def format_price(amount: int) -> str:
    """
    Formats price in Indian notation.
    
    Examples:
    - 7500000  → "₹75.00 Lakh"
    - 10000000 → "₹1.00 Crore"
    - 15500000 → "₹1.55 Crore"
    - 500000   → "₹5.00 Lakh"
    - 92000    → "₹92,000"
    
    Rules:
    - >= 1 Crore: show in Crores with 2 decimal places
    - >= 1 Lakh: show in Lakhs with 2 decimal places
    - < 1 Lakh: show with comma formatting
    """
    pass
```

---

## 5. ChromaDB Strategy

### 5.1 Collection Structure

Use a **single collection** for all properties, with city as a metadata filter.

```python
# rag/vectorstore.py

import chromadb

COLLECTION_NAME = "properties"

def init_vectorstore(persist_directory: str = "chroma_db/") -> chromadb.Collection:
    """
    Initializes ChromaDB with persistent storage.
    
    Single collection: "properties"
    Embedding function: Gemini embeddings
    Distance metric: cosine similarity
    """
    client = chromadb.PersistentClient(path=persist_directory)
    
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}  # Use cosine similarity
    )
    
    return collection
```

**Why single collection:**
- Simpler code — one search function handles all cities
- Metadata filtering (`where: {"city": "bangalore"}`) is fast in ChromaDB
- Easier to do cross-city comparisons later
- Less memory overhead than multiple collections

### 5.2 Document Structure in ChromaDB

```python
# Each property is stored as:
{
    "id": "prop_{city}_{sequential_number}",   # e.g., "prop_blr_0001"
    
    "document": """
        {property_name} - {bhk}BHK {property_type} in {locality}, {city}.
        {area_sqft} sqft carpet area priced at ₹{price} (₹{price_per_sqft}/sqft).
        {facing}-facing unit. Builder: {builder_name}.
        Amenities: {amenities_comma_separated}.
        Possession: {possession_status} - {possession_date}.
        {description_from_listing}
    """,
    
    "metadata": {
        # Filterable fields (used in ChromaDB 'where' clause)
        "city": "bangalore",             # string — exact match filter
        "locality": "whitefield",        # string — exact match filter
        "bhk": 3,                        # int — range filter
        "price": 9200000,               # int — range filter
        "price_per_sqft": 6344,         # int — for comparable analysis
        "area_sqft": 1450,              # int — range filter
        "property_type": "apartment",    # string — exact match filter
        "possession_status": "under_construction",  # string
        
        # Non-filterable but useful metadata
        "builder": "Prestige Group",
        "latitude": 12.9698,
        "longitude": 77.7500,
        "amenities": "pool,gym,clubhouse,playground,parking",
        "facing": "east",
        "rera_id": "PRM/KA/RERA/1234",
        "possession_date": "2027-06",
        "source_url": "https://99acres.com/...",
        "scraped_date": "2026-11-30",
        "listing_title": "Prestige Lakeside Habitat 3BHK"
    }
}
```

### 5.3 Search Implementation

```python
def search_properties(query: str, city: str, filters: dict | None = None, top_k: int = 20) -> list[dict]:
    """
    Two-stage search:
    1. Build ChromaDB 'where' filter from metadata filters
    2. Run semantic search with query embedding
    """
    
    # Stage 1: Build where clause
    where_conditions = {"city": city}
    
    if filters:
        if filters.get("bhk"):
            where_conditions["bhk"] = filters["bhk"]
        if filters.get("max_price"):
            where_conditions["price"] = {"$lte": filters["max_price"]}
        if filters.get("min_price"):
            # ChromaDB supports $and for multiple conditions on same field
            where_conditions["price"] = {"$gte": filters["min_price"]}
        if filters.get("locality"):
            where_conditions["locality"] = filters["locality"]
        if filters.get("property_type"):
            where_conditions["property_type"] = filters["property_type"]
    
    # If multiple conditions, wrap in $and
    if len(where_conditions) > 1:
        where_clause = {"$and": [
            {key: value} for key, value in where_conditions.items()
        ]}
    else:
        where_clause = where_conditions
    
    # Stage 2: Semantic search
    results = collection.query(
        query_texts=[query],
        n_results=top_k,
        where=where_clause,
        include=["documents", "metadatas", "distances"]
    )
    
    # Format results
    properties = []
    for i in range(len(results["ids"][0])):
        prop = {
            "id": results["ids"][0][i],
            "document": results["documents"][0][i],
            "relevance_score": 1 - results["distances"][0][i],  # Convert distance to similarity
            **results["metadatas"][0][i]
        }
        properties.append(prop)
    
    return properties
```

### 5.4 Embedding Strategy

```python
# rag/embeddings.py

from langchain_google_genai import GoogleGenerativeAIEmbeddings

def get_embedding_function():
    """
    Uses Gemini's embedding model (free tier).
    Model: models/embedding-001
    Dimension: 768
    
    Rate limit: 1500 requests per minute (free tier)
    — More than enough for our use case.
    """
    return GoogleGenerativeAIEmbeddings(
        model="models/embedding-001",
        google_api_key=os.getenv("GOOGLE_API_KEY")
    )
```

---

## 6. Data Scraping Strategy

### 6.1 General Approach

```
For each site:
1. Use Playwright (headless browser) — handles JavaScript-rendered content
2. Navigate to search results page for a city
3. Paginate through results (10-20 per page)
4. Extract listing data from each result card
5. For each listing, optionally visit the detail page for more info
6. Save raw data as JSON files in data/raw/{city}/
7. Rate limit: 2-second delay between requests
8. Rotate User-Agent headers
```

### 6.2 Per-Site Strategy

#### 99acres.com

```python
# data/scrapers/scraper_99acres.py

"""
99acres Scraping Strategy
========================

Base URL pattern:
  https://www.99acres.com/search/property/buy/{city}?city={city_id}&preference=S&area_unit=1&res_com=R

City IDs:
  - Delhi: 11
  - Bangalore: 24  
  - Hyderabad: 25
  - Noida: 1526

Page structure:
  - Listings are in <div> with class containing "projectTuple__"
  - Each listing card contains: name, price, area, BHK, locality, builder
  - Pagination via "?page=2", "?page=3", etc.
  - Maximum ~50 pages typically available

Fields to extract per listing:
  - Title/Project name:   div.projectTuple__projectName or h2 within listing
  - Price:                span.projectTuple__price or configurationCards__price
  - Price per sqft:       span containing "/sq.ft" text
  - Area (sqft):          span.projectTuple__area
  - BHK:                  span.projectTuple__bhkList or first child of config card
  - Locality:             span.projectTuple__subHeading (location text)
  - Builder:              a.projectTuple__developerName
  - Possession:           span containing "Possession" text
  - RERA:                 div containing "RERA" text
  - Listing URL:          a.projectTuple__projectName href
  - Description:          p.projectTuple__description (if exists)

Note: CSS class names may change. Use Playwright inspector to verify current selectors.
      Run `playwright codegen https://www.99acres.com` to interactively find selectors.

Anti-scraping measures:
  - Rotate User-Agent (use fake_useragent library or hardcoded list)
  - 2-3 second random delay between pages
  - Don't scrape more than 20 pages per session
  - If blocked, wait 10 minutes and retry
"""

CITIES = {
    "delhi": {"url_slug": "delhi", "city_id": 11},
    "bangalore": {"url_slug": "bangalore", "city_id": 24},
    "hyderabad": {"url_slug": "hyderabad", "city_id": 25},
    "noida": {"url_slug": "noida", "city_id": 1526},
}
```

#### MagicBricks.com

```python
# data/scrapers/scraper_magicbricks.py

"""
MagicBricks Scraping Strategy
==============================

Base URL pattern:
  https://www.magicbricks.com/property-for-sale/residential-real-estate?bedroom=&proptype=Multistorey-Apartment,Builder-Floor-Apartment,Penthouse,Studio-Apartment&cityName={city}

Page structure:
  - Listings are in <div class="mb-srp__card">
  - Each card has property details in nested divs
  - Pagination via AJAX — may need to scroll or click "Load More"

Fields to extract:
  - Title:          h2.mb-srp__card--title
  - Price:          div.mb-srp__card__price--amount
  - Area:           div.mb-srp__card__summary--value (first instance)
  - BHK:            div.mb-srp__card__summary--value (second instance)  
  - Location:       div.mb-srp__card__society--name and mb-srp__card__society--location
  - Builder:        div.mb-srp__card__developer--name
  - Detail URL:     a.mb-srp__card href

Similar anti-scraping approach as 99acres.
"""
```

#### Housing.com

```python
# data/scrapers/scraper_housing.py

"""
Housing.com Scraping Strategy
==============================

Base URL pattern:
  https://housing.com/in/buy/{city}/{city}

Note: Housing.com is heavily JavaScript-rendered.
      MUST use Playwright (not BeautifulSoup alone).

Page structure:
  - React-based SPA — content loads dynamically
  - Use Playwright to wait for content to render
  - Listings in cards with data attributes

This is the hardest site to scrape. Consider using it as a secondary/fallback source.
Prioritize 99acres and MagicBricks.
"""
```

### 6.3 Scraper CLI

```python
# data/scrapers/run_scraper.py

"""
Usage:
  python data/scrapers/run_scraper.py --city bangalore --source 99acres --pages 10
  python data/scrapers/run_scraper.py --city all --source all --pages 5
  python data/scrapers/run_scraper.py --city delhi --source magicbricks --pages 10

Arguments:
  --city:    delhi | bangalore | hyderabad | noida | all
  --source:  99acres | magicbricks | housing | all
  --pages:   Number of search result pages to scrape (default: 10)
  --output:  Output directory (default: data/raw/{city}/)

Output:
  Saves JSON files: data/raw/{city}/{source}_{timestamp}.json
  
  Each JSON file is a list of property dicts:
  [
      {
          "source": "99acres",
          "scraped_at": "2026-11-30T12:00:00",
          "title": "...",
          "price": 9200000,
          "price_per_sqft": 6344,
          "bhk": 3,
          "area_sqft": 1450,
          "locality": "whitefield",
          "city": "bangalore",
          "builder": "Prestige Group",
          "possession": "Jun 2027",
          "rera_id": "PRM/KA/...",
          "description": "...",
          "source_url": "https://...",
          "amenities_raw": "Swimming Pool, Gym, ..."
      },
      ...
  ]
"""
```

### 6.4 Data Cleaning & Normalization

```python
# data/processors/cleaner.py

"""
Data Cleaning Pipeline
=====================

Takes raw scraped JSON and normalizes it.

Steps:
1. Deduplicate: Remove listings with same title + locality + price
2. Price normalization:
   - "₹92 Lac" → 9200000
   - "₹1.2 Cr" → 12000000
   - "₹92,00,000" → 9200000
   - "Price on Request" → None (exclude from price filters)
3. Area normalization:
   - "1450 sq.ft." → 1450
   - "1450 sqft" → 1450
   - "135 sq.m." → 1453 (convert sqm to sqft)
4. BHK extraction:
   - "3 BHK Apartment" → 3
   - "3BHK" → 3
   - "3 Bed" → 3
5. Locality normalization:
   - Lowercase
   - Strip "sector" prefixes: "Sector 150, Noida" → "sector 150"
   - Map common aliases: "MG Road" and "Mahatma Gandhi Road" → "mg road"
6. Amenities parsing:
   - Split comma-separated string into list
   - Normalize names: "Swimming Pool" → "pool", "Gymnasium" → "gym"
   - Standard amenity list: pool, gym, clubhouse, parking, playground,
     garden, security, power_backup, lift, intercom
7. Add calculated fields:
   - price_per_sqft = price / area_sqft
8. Validate:
   - Drop listings with no price AND no area
   - Drop listings with price < ₹1 Lakh (likely errors)
   - Drop listings with area < 100 sqft (likely errors)
"""
```

### 6.5 Geocoding (Adding Lat/Lng)

```python
# data/processors/geocoder.py

"""
Geocoding Strategy
==================

We need lat/lng for map pins and nearby amenity search.

Approach (completely free, no API key):
1. Use OpenStreetMap Nominatim API (free, 1 request/second)
   URL: https://nominatim.openstreetmap.org/search?q={locality},{city},India&format=json
   
2. Cache results in a local JSON file (locality → coordinates mapping)
   So we only geocode each locality once.

3. For properties that already have coordinates from scraping, use those directly.

4. Fallback: If Nominatim can't find the locality, try with just the city name
   (less precise but better than nothing).

Rate limit: MUST wait 1 second between requests (Nominatim policy).
User-Agent: MUST set a custom User-Agent header (Nominatim policy).
"""
```

### 6.6 Data Ingestion (Into ChromaDB)

```python
# data/ingestion.py

"""
Usage:
  python data/ingestion.py --city bangalore
  python data/ingestion.py --city all
  python data/ingestion.py --city delhi --clean   # Wipe and re-ingest

Steps:
1. Load cleaned JSON data from data/raw/{city}/
2. For each property, create the document text (see ChromaDB section)
3. Generate embedding using Gemini
4. Upsert into ChromaDB with metadata

Batch processing:
- ChromaDB supports batch upserts
- Process in batches of 50 to stay within Gemini rate limits
- Add 1-second delay between batches

Deduplication:
- Use property ID as ChromaDB document ID
- Upsert (not insert) so re-running ingestion updates existing data

Expected volume:
- ~200-500 listings per city per scrape
- Total: ~1000-2000 listings across 4 cities
- ChromaDB handles this easily
"""
```

---

## 7. Authentication Implementation

### 7.1 Email + Password Auth

```python
# auth/auth_manager.py

"""
Authentication Flow
==================

SIGNUP:
1. User enters: name, email, password, confirm password
2. Validate:
   - Email format (regex)
   - Password: minimum 8 chars, at least 1 number, 1 uppercase
   - Passwords match
   - Email not already registered
3. Hash password with bcrypt (12 rounds)
4. Insert into users table
5. Create session in st.session_state
6. Redirect to main app

LOGIN:
1. User enters: email, password
2. Look up user by email
3. Verify password with bcrypt
4. If match, create session
5. If no match, show error "Invalid email or password"

SESSION:
- Store in st.session_state: user_id, email, name, is_authenticated
- Session persists until browser tab is closed or user logs out
- Check st.session_state["is_authenticated"] on every page load

LOGOUT:
- Clear st.session_state
- Redirect to login page
"""
```

### 7.2 Google OAuth (Optional)

```python
# auth/google_oauth.py

"""
Google OAuth Setup (Free)
=========================

SETUP STEPS:
1. Go to https://console.cloud.google.com
2. Create a new project (or use existing)
3. Go to "APIs & Services" > "OAuth consent screen"
4. Configure: External, app name "FindHome AI", your email
5. Go to "Credentials" > "Create Credentials" > "OAuth 2.0 Client ID"
6. Application type: "Web application"
7. Authorized redirect URIs: 
   - http://localhost:8501 (development)
   - https://your-app.streamlit.app (production)
8. Copy Client ID and Client Secret to .env

FLOW IN STREAMLIT:
1. Show "Sign in with Google" button on login page
2. Button redirects to Google's OAuth URL
3. User authorizes, Google redirects back with auth code
4. Exchange auth code for access token
5. Use access token to get user's email and name from Google
6. Check if user exists in DB:
   - If yes: log them in
   - If no: create new user with auth_provider="google"
7. Create session

LIBRARY: Use `google-auth` and `google-auth-oauthlib` packages

IF WE DROP GOOGLE OAUTH LATER:
- Users who signed up with Google still have their data (favorites, history)
- Show them a "Set Password" page on next login attempt
- Once they set a password, update auth_provider to "email"
- Their account continues with email+password auth
- NO DATA IS DELETED

COST: Completely free. Google OAuth has no usage charges.
The only "cost" is the initial setup time (~15 minutes).
"""
```

---

## 8. Streamlit UI & Page Routing

### 8.1 Multi-Page Structure

```python
# app.py — Entry point

"""
Streamlit Multi-Page App Structure
===================================

Streamlit supports multi-page apps natively.
Pages are defined in a `pages/` directory.

File structure:
  app.py                    # Entry: handles auth check, routing
  pages/
    1_🏠_Home.py            # Main app (chat + listings + map)
    2_❤️_Favorites.py       # User's saved properties
    3_🕐_History.py         # Search history
    4_📊_Compare.py         # Comparison page (accessed via link)

App.py logic:
1. Check if user is authenticated (st.session_state)
2. If not: show login/signup page
3. If yes: show sidebar with navigation + user info
"""

import streamlit as st

# Page config (must be first Streamlit command)
st.set_page_config(
    page_title="FindHome AI",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Check authentication
if not st.session_state.get("is_authenticated", False):
    # Show login page
    show_login_page()
else:
    # Show main app with sidebar navigation
    show_main_app()
```

### 8.2 Comparison Page Link Mechanism

```python
# How comparison links work in Streamlit:

"""
APPROACH: Use query parameters

When the agent generates a comparison:
1. Save comparison data to SQLite with a UUID
2. Generate link: "/?page=compare&id=abc123-uuid"
3. Display link in chat

When user clicks the link:
1. Streamlit reads query params: st.query_params
2. If "page" == "compare" and "id" exists:
   - Load comparison data from SQLite
   - Render the comparison page
3. Otherwise, render normal main page

Implementation:

In the chat, the agent outputs:
  "👉 [View Full Comparison](?page=compare&id=abc123)"

In app.py:
  params = st.query_params
  if params.get("page") == "compare":
      comparison_id = params.get("id")
      render_comparison_page(comparison_id)
  else:
      render_main_page()

The comparison page (ui/components/comparison_page.py):
  1. Loads comparison data from SQLite by UUID
  2. Renders side-by-side property cards
  3. Shows neighborhood score comparison
  4. Shows financial comparison
  5. Shows AI verdict
  6. Has "Back to Chat" button that clears query params
"""
```

### 8.3 Map Component

```python
# ui/components/map_view.py

"""
Map Implementation using Folium + streamlit-folium

How it works:
1. Create a Folium map centered on the city's coordinates
2. Add a marker (pin) for each property in display_properties
3. Each marker has a popup with:
   - Property name
   - Price
   - BHK & area
   - "Get Directions" link (Google Maps)
4. Render the map using streamlit_folium.st_folium()

City centers:
  CITY_CENTERS = {
      "delhi": [28.6139, 77.2090],
      "bangalore": [12.9716, 77.5946],
      "hyderabad": [17.3850, 78.4867],
      "noida": [28.5355, 77.3910]
  }

Pin colors by match score:
  - 90-100%: green
  - 70-89%: orange
  - Below 70%: red

Google Maps direction link in popup:
  f'<a href="https://www.google.com/maps/dir/?api=1&destination={lat},{lng}" target="_blank">📍 Get Directions</a>'
"""

import folium
from streamlit_folium import st_folium

def render_map(properties: list[dict], city: str):
    """
    Renders an interactive map with property pins.
    
    Args:
        properties: List of property dicts with latitude, longitude, name, price, etc.
        city: Current city for centering the map
    
    Returns:
        Rendered Streamlit-Folium map component
    """
    center = CITY_CENTERS[city]
    m = folium.Map(location=center, zoom_start=12, tiles="OpenStreetMap")
    
    for prop in properties:
        # Determine pin color
        score = prop.get("match_score", 50)
        color = "green" if score >= 90 else "orange" if score >= 70 else "red"
        
        # Build popup HTML
        directions_url = f"https://www.google.com/maps/dir/?api=1&destination={prop['latitude']},{prop['longitude']}"
        popup_html = f"""
        <div style="width: 200px;">
            <b>{prop['listing_title']}</b><br>
            💰 {format_price(prop['price'])}<br>
            🏠 {prop['bhk']}BHK · {prop['area_sqft']} sqft<br>
            📍 {prop['locality'].title()}<br>
            ⭐ Match: {score}%<br>
            <a href="{directions_url}" target="_blank">📍 Get Directions</a>
        </div>
        """
        
        folium.Marker(
            location=[prop["latitude"], prop["longitude"]],
            popup=folium.Popup(popup_html, max_width=250),
            icon=folium.Icon(color=color, icon="home", prefix="fa"),
            tooltip=prop["listing_title"]
        ).add_to(m)
    
    st_folium(m, width=700, height=450)
```

### 8.4 Traditional Filters Component

```python
# ui/components/filters.py

"""
Sidebar Filters
===============

Placed in the Streamlit sidebar. These filters work ALONGSIDE the chat —
if a user sets filters AND types a query, both are applied.

Filters:
1. City selector (dropdown) — always visible at top
2. BHK (multiselect: 1, 2, 3, 4+)
3. Price range (slider: ₹10L to ₹5Cr, step ₹5L)
4. Locality (dropdown — populated based on selected city)
5. Property type (dropdown: All, Apartment, Villa, Plot)
6. Possession (radio: All, Ready to Move, Under Construction)
7. Sort by (dropdown: Relevance, Price Low→High, Price High→Low, Area, Match Score)

Filter state is stored in st.session_state["traditional_filters"]
and merged with extracted_filters from chat in the Scout agent.

Locality dropdown options per city:
  LOCALITIES = {
      "delhi": ["dwarka", "rohini", "saket", "vasant kunj", "janakpuri", "pitampura", ...],
      "bangalore": ["whitefield", "electronic city", "sarjapur", "hsr layout", "koramangala", ...],
      "hyderabad": ["gachibowli", "hitech city", "kondapur", "kukatpally", "miyapur", ...],
      "noida": ["sector 150", "sector 137", "sector 75", "sector 44", "greater noida west", ...]
  }
  
  These are populated dynamically from ChromaDB metadata after data ingestion:
  localities = collection.get(where={"city": city}, include=["metadatas"])
  unique_localities = set(m["locality"] for m in localities["metadatas"])
"""
```

---

## 9. Error Handling Specification

### 9.1 Error Scenarios & Responses

| Scenario | Detection | User-Facing Message | Technical Action |
|----------|-----------|-------------------|-----------------|
| **No search results** | `search_results` is empty | "I couldn't find any properties matching your criteria. Try broadening your search — maybe increase the budget or try a nearby locality?" | Log the query for analysis. Suggest relaxed filters. |
| **Gemini API rate limit** | HTTP 429 response | "I'm thinking... give me a moment." (auto-retry) | Retry with exponential backoff: 2s, 4s, 8s. Max 3 retries. If all fail: "I'm experiencing high traffic. Please try again in a minute." |
| **Gemini API key invalid** | HTTP 401/403 response | "There's a configuration issue. Please contact the admin." | Log error. Show setup instructions in dev mode. |
| **ChromaDB empty** | Collection has 0 documents | "No property data has been loaded yet. Please run the data scraper first." | Show data setup instructions. |
| **Scraper blocked** | HTTP 403 or CAPTCHA detected | N/A (scraper is offline) | Log the block. Wait 10 minutes. Rotate User-Agent. Try alternative source. |
| **Scraper returns no data** | Empty results after parsing | N/A (scraper is offline) | Log warning. Check if selectors changed. Alert developer. |
| **Invalid user input** | LLM can't extract any filters | "I didn't quite understand that. Could you tell me what you're looking for? For example: '3BHK in Bangalore under ₹80 lakhs'" | Don't crash. Ask for clarification. |
| **Overpass API down** | HTTP error or timeout | "I couldn't fetch neighborhood data right now. Here are the properties without area scores." | Serve results without area analysis. Cache previous results. |
| **SQLite locked** | Database locked error | No visible error (auto-retry) | Retry after 100ms, up to 3 times. Use WAL mode for better concurrency. |
| **Login fails** | Wrong password | "Invalid email or password. Please try again." | Don't reveal which field is wrong (security). |
| **Comparison with invalid IDs** | Property ID not found | "I couldn't find one of the properties to compare. It may have been removed. Please try selecting from the current results." | Log the missing ID. Gracefully skip it. |
| **Map fails to render** | Folium/JS error | Show property cards without map | Log error. Display text fallback. |
| **Google OAuth fails** | OAuth error response | "Google sign-in isn't available right now. Please use email login." | Log error. Fall back to email auth. Don't block the user. |

### 9.2 Global Error Handler

```python
# In every agent node and UI component:

"""
Wrap all LLM calls and external API calls in try/except.

Pattern:
    try:
        result = call_gemini(prompt)
    except RateLimitError:
        time.sleep(2)
        result = call_gemini(prompt)  # Retry once
    except AuthenticationError:
        log.error("API key invalid")
        return {"response": "Configuration error. Please check API key."}
    except Exception as e:
        log.error(f"Unexpected error: {e}")
        return {"response": "Something went wrong. Please try again."}

NEVER show raw error messages or stack traces to the user.
ALWAYS provide a friendly fallback message.
ALWAYS log the full error for debugging.
"""
```

---

## 10. Caching Strategy

### 10.1 What to Cache

| Data | Cache Duration | Why |
|------|---------------|-----|
| **Neighborhood amenities** (OSM Overpass) | 7 days | Schools/hospitals don't move. Reduces API calls significantly. |
| **Geocoding results** (Nominatim) | 30 days | Coordinates don't change. Avoids hitting rate limit. |
| **City locality list** | 1 day | Only changes when new data is ingested. |
| **LLM responses for identical queries** | 1 hour | Same search = same results (data doesn't change that fast). |
| **Area scores for a locality** | 7 days | Same as amenities — locality doesn't change daily. |
| **User's last search results** | Session | For referencing "property #2" in conversation. |

### 10.2 Implementation

```python
"""
Caching is implemented using Streamlit's built-in @st.cache_data and @st.cache_resource decorators.

@st.cache_resource — For heavy objects initialized once:
  - ChromaDB client/collection
  - LangGraph compiled graph
  - Gemini LLM client

@st.cache_data(ttl=3600) — For function results cached by arguments:
  - Overpass API responses (ttl=7 days)
  - Geocoding results (ttl=30 days)
  - Locality lists (ttl=1 day)

For LLM response caching:
  - Use a simple dict stored in st.session_state
  - Key: hash of (query + city + filters)
  - Value: response
  - Clear on session end or manual refresh
  
  This avoids burning Gemini free tier tokens on repeated identical queries.
"""
```

---

## 11. Configuration & Environment Variables

### 11.1 Settings File

```python
# config/settings.py

"""
Centralized configuration. All magic numbers and constants live here.
"""

# App
APP_NAME = "FindHome AI"
APP_VERSION = "1.0.0"
APP_DESCRIPTION = "Your AI-powered home buying companion"

# Cities
SUPPORTED_CITIES = {
    "delhi": {"display_name": "New Delhi", "center": [28.6139, 77.2090], "zoom": 11},
    "bangalore": {"display_name": "Bangalore", "center": [12.9716, 77.5946], "zoom": 11},
    "hyderabad": {"display_name": "Hyderabad", "center": [17.3850, 78.4867], "zoom": 11},
    "noida": {"display_name": "Noida", "center": [28.5355, 77.3910], "zoom": 12},
}

# LLM
GEMINI_MODEL = "gemini-2.0-flash"      # Free tier model
GEMINI_EMBEDDING_MODEL = "models/embedding-001"
GEMINI_TEMPERATURE = 0.3                # Low temperature for factual responses
GEMINI_MAX_OUTPUT_TOKENS = 2048
GEMINI_RATE_LIMIT_RPM = 15             # Free tier: 15 requests per minute
RETRY_DELAY_SECONDS = 2
MAX_RETRIES = 3

# RAG
CHROMA_COLLECTION_NAME = "properties"
CHUNK_SIZE = 500                        # Characters per chunk (not needed — we store full property as one doc)
SEARCH_TOP_K = 20                       # Retrieve top 20, then LLM re-ranks to top 10
SIMILARITY_THRESHOLD = 0.5             # Minimum similarity score to include

# Scraping
SCRAPE_DELAY_MIN = 2                   # Min seconds between requests
SCRAPE_DELAY_MAX = 4                   # Max seconds (random delay in range)
MAX_PAGES_DEFAULT = 10                 # Default pages to scrape per city per source
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ...",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ...",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 ...",
]

# Auth
BCRYPT_ROUNDS = 12
MIN_PASSWORD_LENGTH = 8
SESSION_EXPIRY_HOURS = 24

# Area Analysis
AMENITY_SEARCH_RADIUS_METERS = 3000    # 3km radius for nearby amenities
OVERPASS_API_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_RATE_LIMIT_SECONDS = 1        # 1 request per second

# Geocoding
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_RATE_LIMIT_SECONDS = 1       # 1 request per second
NOMINATIM_USER_AGENT = "FindHomeAI/1.0"

# Finance
DEFAULT_LOAN_LTV = 0.80               # 80% loan-to-value
DEFAULT_INTEREST_RATE = 8.5            # Annual interest rate %
DEFAULT_TENURE_YEARS = 20
EMI_TO_INCOME_RATIO = 0.30            # EMI should be < 30% of monthly income

# Area Score Weights
AREA_SCORE_WEIGHTS = {
    "schools": 0.15,
    "healthcare": 0.15,
    "transit": 0.20,
    "shopping": 0.10,
    "green_spaces": 0.10,
    "safety": 0.15,
    "growth": 0.15,
}

# City Average Appreciation Rates (annual %)
CITY_APPRECIATION_RATES = {
    "delhi": {"low": 5, "mid": 7, "high": 9},
    "bangalore": {"low": 8, "mid": 10, "high": 13},
    "hyderabad": {"low": 10, "mid": 12, "high": 15},
    "noida": {"low": 6, "mid": 8, "high": 11},
}

# UI
MAX_PROPERTIES_DISPLAYED = 10         # Max property cards shown
MAX_CHAT_HISTORY = 50                 # Max messages kept in chat
MAP_DEFAULT_ZOOM = 12
PROPERTY_CARD_IMAGE_HEIGHT = 150      # px
```

---

## 12. Deployment to Streamlit Cloud

### Step-by-Step Deployment

```
1. Push code to GitHub (public or private repo)

2. Go to https://share.streamlit.io
   - Sign in with GitHub

3. Click "New app"
   - Select your repo: github.com/<username>/findhome-ai
   - Branch: main
   - Main file path: app.py

4. Click "Advanced settings"
   - Add secrets (equivalent of .env):
     GOOGLE_API_KEY = "your-key-here"
     SECRET_KEY = "your-secret-key"
     GOOGLE_CLIENT_ID = "..."        # Optional
     GOOGLE_CLIENT_SECRET = "..."    # Optional

5. Click "Deploy"
   - Streamlit builds and deploys your app
   - You get a URL: https://findhome-ai.streamlit.app

6. The app now auto-deploys on every push to main branch.
```

### Deployment Considerations

```
IMPORTANT NOTES FOR STREAMLIT CLOUD:

1. FILE SYSTEM: Streamlit Cloud gives you a writable filesystem BUT it's ephemeral.
   Files created at runtime (SQLite DB, ChromaDB) are lost on app restart/redeploy.
   
   SOLUTIONS:
   a) Include pre-built ChromaDB and SQLite in the git repo (< 100MB is fine)
   b) OR use a free external DB (Supabase free tier) for user data
   c) ChromaDB can be pre-built locally and committed to the repo
   
   RECOMMENDED APPROACH FOR V1:
   - Pre-scrape data locally
   - Build ChromaDB locally
   - Commit the chroma_db/ folder to git (add to .gitattributes for LFS if large)
   - SQLite for user data: Accept that user data resets on redeploy for V1
     (or use Supabase free tier — 500MB, no credit card needed)

2. MEMORY: 1GB RAM limit
   - ChromaDB with <50K documents fits easily
   - Monitor with st.cache metrics

3. SECRETS: Never commit .env or API keys to git
   - Use Streamlit Cloud's secrets management
   - Access via st.secrets["GOOGLE_API_KEY"]

4. PACKAGES: Streamlit Cloud reads requirements.txt automatically
   - Playwright needs special setup: add a packages.txt with:
     libglib2.0-0
     libnss3
     libgconf-2-4
     libfontconfig1
   - BUT: Scraping runs locally, not on Streamlit Cloud
     So Playwright is only needed in dev, not in requirements.txt for deployment
     Create a separate requirements-dev.txt for scraping dependencies

5. CUSTOM DOMAIN: Not available on free tier
   - Your URL will be: https://findhome-ai.streamlit.app
   - Custom domains need Streamlit Teams ($)
```

---

> [!IMPORTANT]
> This implementation spec + the [Blueprint](file:///C:/Users/Sannidhya%20Rai/.gemini/antigravity/brain/5e8b539f-e4fd-410f-b84c-9f3517b0a59b/FindHome-AI-Blueprint.md) together contain everything needed to build FindHome AI from scratch. Any developer or AI coding assistant reading both documents should be able to implement the full project without making assumptions.
