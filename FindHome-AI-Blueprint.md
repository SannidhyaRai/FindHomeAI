# 🏠 FindHome AI — Complete Project Blueprint

> **Your AI-powered home buying companion.** Tell it what you want — it finds, analyzes, compares, and advises.

---

## 📋 Project Summary

| Field | Detail |
|-------|--------|
| **Project Name** | FindHome AI |
| **Type** | Multi-Agent RAG Application |
| **Target User** | Home buyers in India |
| **Cities (V1)** | New Delhi, Bangalore, Hyderabad, Noida |
| **Language** | English |
| **Budget** | ₹0 — fully free-tier stack |
| **Framework** | LangGraph (agent orchestration) |
| **Deployment** | Streamlit Cloud (free) |

---

## 🎯 What It Does

A buyer opens FindHome AI, describes what they're looking for in natural language, and the system:

1. **Finds matching properties** across the selected city
2. **Scores the neighborhood** (schools, hospitals, transit, safety)
3. **Analyzes the finances** (fair price, ROI, EMI breakdown)
4. **Shows results on a map** with Google Maps direction links
5. **Generates a comparison page** when asked to compare properties

All through a conversational chat + visual listing cards + interactive map.

---

## 🏗️ Architecture

### High-Level System Design

```
┌──────────────────────────────────────────────────────────────┐
│                        STREAMLIT CLOUD                       │
│                                                              │
│  ┌──────────────────────┬─────────────────────────────────┐  │
│  │                      │                                 │  │
│  │   💬 Chat Panel      │   🏘️ Listings + 📍 Map Panel    │  │
│  │                      │                                 │  │
│  │  Conversational UI   │  Property Cards + Leaflet Map   │  │
│  │  (User ↔ Agents)     │  with Pins + Google Maps Links  │  │
│  │                      │                                 │  │
│  └──────────┬───────────┴──────────────────┬──────────────┘  │
│             │                              │                 │
│             ▼                              │                 │
│  ┌──────────────────────┐                  │                 │
│  │  🧠 Coordinator      │◄─────────────────┘                 │
│  │  Agent (LangGraph)   │                                    │
│  └──────────┬───────────┘                                    │
│             │                                                │
│    ┌────────┼────────────────┐                                │
│    ▼        ▼                ▼                                │
│  ┌──────┐ ┌──────────┐ ┌──────────┐                          │
│  │Scout │ │  Area    │ │ Finance  │  ◄── V1 Agents           │
│  │Agent │ │ Analyst  │ │  Agent   │                          │
│  └──┬───┘ └────┬─────┘ └────┬─────┘                          │
│     │          │             │                                │
│     ▼          ▼             ▼                                │
│  ┌──────────────────────────────────┐                        │
│  │        ChromaDB (Vector DB)      │  ◄── RAG Layer         │
│  │   + SQLite (Users, Favorites)    │                        │
│  └──────────────────────────────────┘                        │
│                    │                                         │
└────────────────────┼─────────────────────────────────────────┘
                     │
                     ▼
           Google Gemini API (Free)
           ├── LLM (gemini-2.0-flash)
           └── Embeddings
```

### Agent Communication Flow (LangGraph)

```mermaid
flowchart TD
    A["👤 User Input"] --> B["🧠 Coordinator"]
    B -->|"intent: search"| C["🔍 Scout Agent"]
    B -->|"intent: analyze_area"| D["📍 Area Analyst"]
    B -->|"intent: financials"| E["💰 Finance Agent"]
    B -->|"intent: compare"| F["📊 Comparison Generator"]
    B -->|"intent: general_chat"| G["💬 Direct LLM Response"]

    C -->|"properties found"| H["Format Results"]
    D -->|"livability score"| H
    E -->|"financial report"| H

    C -->|"needs area analysis"| D
    C -->|"needs price check"| E

    F -->|"generates page"| I["🔗 Comparison Page Link"]

    H --> J["📱 Display: Chat + Cards + Map"]
```

---

## 🔧 Tech Stack

| Layer | Technology | Cost |
|-------|-----------|------|
| **LLM** | Google Gemini 2.0 Flash (free tier) | ₹0 |
| **Embeddings** | Gemini Embeddings | ₹0 |
| **Agent Framework** | LangGraph | ₹0 (open source) |
| **RAG / Vector DB** | ChromaDB (embedded) | ₹0 |
| **Database** | SQLite | ₹0 |
| **Auth** | Email+Password (custom) + Google OAuth | ₹0 |
| **Frontend** | Streamlit | ₹0 |
| **Map** | Folium / Streamlit-Folium (OpenStreetMap) | ₹0 |
| **Neighborhood Data** | OpenStreetMap Overpass API | ₹0 |
| **Data Collection** | BeautifulSoup + Playwright (scraping) | ₹0 |
| **Hosting** | Streamlit Cloud | ₹0 |
| **Version Control** | GitHub | ₹0 |
| **Total** | | **₹0** |

---

## 👥 Authentication System

### Email + Password
- Hash passwords with **bcrypt**
- Store in SQLite `users` table
- Session management via Streamlit's `st.session_state`

### Google Sign-In
- Uses Google OAuth 2.0 (free, needs Google Cloud Console setup)
- If we drop Google Sign-In later, user data stays intact — Google users get migrated to email+password with a "set password" prompt

### Database Schema

```sql
-- Users table
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT,              -- NULL for Google-only users
    name TEXT,
    auth_provider TEXT DEFAULT 'email',  -- 'email' or 'google'
    google_id TEXT,                  -- NULL for email users
    preferred_city TEXT DEFAULT 'bangalore',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Favorites
CREATE TABLE favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    property_id TEXT NOT NULL,       -- References ChromaDB document ID
    property_data JSON,             -- Cached property details
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Search History
CREATE TABLE search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    query TEXT NOT NULL,
    city TEXT,
    results_summary JSON,           -- Top 3 results cached
    searched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Comparison Pages (for shareable links)
CREATE TABLE comparisons (
    id TEXT PRIMARY KEY,            -- UUID for URL
    user_id INTEGER REFERENCES users(id),
    property_ids JSON NOT NULL,     -- List of property IDs
    comparison_data JSON,           -- Pre-generated comparison
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 🤖 V1 Agents — Detailed Design

### Agent 1: 🔍 Scout Agent (Property Matchmaker)

| Aspect | Detail |
|--------|--------|
| **Purpose** | Find properties matching natural language criteria |
| **RAG Source** | ChromaDB — property listings |
| **Input** | User query + city filter + optional traditional filters |
| **Output** | Ranked list of properties with match score and reasoning |

**How it works:**
1. Receives user query: *"3BHK under ₹1Cr near metro in Whitefield"*
2. Extracts structured criteria via LLM: `{bhk: 3, max_price: 10000000, locality: "Whitefield", near: "metro"}`
3. Applies traditional filters (if set) on metadata
4. Runs semantic search on ChromaDB with the query
5. Re-ranks results using LLM with reasoning
6. Returns top N properties with match % and explanation

**Tools available to this agent:**
- `search_properties(query, filters)` — semantic search + metadata filter
- `get_property_details(property_id)` — full details of a specific listing
- `get_nearby_amenities(lat, lng, type)` — schools, hospitals, transit via OSM

---

### Agent 2: 📍 Area Analyst (Neighborhood Intelligence)

| Aspect | Detail |
|--------|--------|
| **Purpose** | Evaluate and score neighborhoods |
| **RAG Source** | ChromaDB — neighborhood data, reviews, stats |
| **Input** | Locality/area name or property location |
| **Output** | Livability scorecard with category breakdown |

**Scoring Categories:**

| Category | Data Source | Weight |
|----------|-----------|--------|
| 🏫 Schools | OSM Overpass API | 15% |
| 🏥 Healthcare | OSM Overpass API | 15% |
| 🚇 Transit | OSM Overpass API | 20% |
| 🛒 Shopping & Daily Needs | OSM Overpass API | 10% |
| 🌳 Green Spaces & Parks | OSM Overpass API | 10% |
| 🔒 Safety | NCRB data / general city data | 15% |
| 🏗️ Infrastructure Growth | News, master plans | 15% |

**Output format:**
```
📍 Whitefield, Bangalore — Livability Score: 82/100

🏫 Schools:      ████████░░  8/10  (5 schools within 2km)
🏥 Healthcare:   ███████░░░  7/10  (3 hospitals within 3km)
🚇 Transit:      █████████░  9/10  (Metro station 500m)
🛒 Shopping:     ████████░░  8/10  (Phoenix Mall, D-Mart nearby)
🌳 Green Spaces: ██████░░░░  6/10  (1 park within 1km)
🔒 Safety:       ████████░░  8/10  (Low crime rate area)
🏗️ Growth:       █████████░  9/10  (Metro expansion, IT corridor)
```

---

### Agent 3: 💰 Finance Agent (Investment Analyzer)

| Aspect | Detail |
|--------|--------|
| **Purpose** | Analyze if a property is a good financial decision |
| **RAG Source** | ChromaDB — market reports, comparable sales, price trends |
| **Input** | Property details + user's budget/loan preferences |
| **Output** | Financial report with fair value, ROI, EMI |

**Analysis it provides:**

| Metric | How It's Calculated |
|--------|-------------------|
| **Fair Value Estimate** | Compare price/sqft with similar properties in area |
| **Price Trend** | Historical prices in that locality (from scraped data) |
| **EMI Breakdown** | Based on loan amount, interest rate, tenure |
| **Rental Yield** | Expected rent / property price × 100 |
| **5-Year ROI Estimate** | Based on area growth rate + infrastructure projects |
| **Buy vs Rent** | Total cost of buying vs renting over 10 years |

**Tools available to this agent:**
- `get_comparable_sales(locality, bhk, area_range)` — similar properties & prices
- `calculate_emi(principal, rate, tenure)` — EMI calculator
- `get_price_trend(locality, years)` — historical price data
- `estimate_rental_yield(property)` — expected rental income

---

### 🧠 Coordinator Agent (Router)

The coordinator is the main conversational agent that:
1. Maintains conversation context
2. Classifies user intent
3. Routes to the right agent(s)
4. Combines multi-agent responses
5. Handles general conversation

**Intent Classification:**

| Intent | Routes To | Example Query |
|--------|-----------|--------------|
| `search` | Scout | "Find me a 3BHK in Noida" |
| `area_info` | Area Analyst | "How is Whitefield for families?" |
| `financial` | Finance | "Is ₹95L fair for this flat?" |
| `compare` | Scout + Finance + Comparison | "Compare property 1 and 3" |
| `search_and_analyze` | Scout → Area → Finance | "Best 3BHK under ₹1Cr with good schools" |
| `general` | Direct LLM | "What's a good EMI to salary ratio?" |

---

## 🖥️ UI Design

### Page Structure

```
📄 Pages:
├── 🔐 Login / Sign Up Page
├── 🏠 Main App (Chat + Listings + Map)
├── 📊 Comparison Page (dynamic, via link)
├── ❤️ My Favorites
└── 🕐 Search History
```

### Main App Layout

```
┌─────────────────────────────────────────────────────────────────┐
│  🏠 FindHome AI          [Delhi ▼] [Filters 🔽]    [❤️] [👤]   │
├─────────────────────────────┬───────────────────────────────────┤
│                             │                                   │
│   💬 CHAT PANEL             │   🏘️ RESULTS PANEL                │
│                             │                                   │
│   AI: Welcome! What kind    │   ┌─ Filters Bar ──────────────┐  │
│   of home are you looking   │   │ BHK [All▼] Price [▼] Area  │  │
│   for?                      │   │ Locality [▼]  Sort [▼]     │  │
│                             │   └────────────────────────────┘  │
│   You: 3BHK in Noida       │                                   │
│   under 80 lakhs near      │   ┌─ Property Card ────────────┐  │
│   metro                     │   │ 🏢 ATS Destinaire           │  │
│                             │   │ 3BHK · ₹76L · 1650 sqft   │  │
│   AI: Found 4 matching     │   │ 📍 Sector 150, Noida       │  │
│   properties! Here's why   │   │ ⭐ Match: 94%               │  │
│   #1 is the best fit:      │   │ [❤️ Save] [📍 Directions]   │  │
│   ...                       │   ├────────────────────────────┤  │
│                             │   │ 🏢 Gulshan Botnia           │  │
│   You: Compare #1 and #2   │   │ 3BHK · ₹72L · 1480 sqft   │  │
│                             │   │ 📍 Sector 144, Noida       │  │
│   AI: I've generated a     │   │ ⭐ Match: 89%               │  │
│   detailed comparison:      │   │ [❤️ Save] [📍 Directions]   │  │
│   👉 [View Comparison]      │   └────────────────────────────┘  │
│                             │                                   │
│                             │   📍 MAP VIEW                     │
│                             │   ┌────────────────────────────┐  │
│                             │   │    🔴 ATS Destinaire       │  │
│                             │   │         📍                  │  │
│                             │   │                   📍        │  │
│                             │   │              Gulshan  🔴    │  │
│                             │   │    📍                       │  │
│                             │   └────────────────────────────┘  │
│                             │                                   │
├─────────────────────────────┴───────────────────────────────────┤
│  [Type your message...                              ] [Send 📤] │
└─────────────────────────────────────────────────────────────────┘
```

### Comparison Page (Opened via link in chat)

```
┌───────────────────────────────────────────────────────────────┐
│  📊 Property Comparison — FindHome AI                         │
├───────────────────────────────┬───────────────────────────────┤
│        🏢 ATS Destinaire      │      🏢 Gulshan Botnia        │
├───────────────────────────────┼───────────────────────────────┤
│  Price: ₹76,00,000           │  Price: ₹72,00,000            │
│  Price/sqft: ₹4,606          │  Price/sqft: ₹4,864           │
│  Area: 1650 sqft             │  Area: 1480 sqft              │
│  BHK: 3                      │  BHK: 3                       │
│  Location: Sector 150        │  Location: Sector 144         │
│  Possession: Dec 2027        │  Possession: Mar 2027         │
│  RERA: ✅ Registered          │  RERA: ✅ Registered           │
├───────────────────────────────┴───────────────────────────────┤
│                                                               │
│  📍 Neighborhood Score                                        │
│  ┌─────────────────────────┬─────────────────────────┐       │
│  │ ATS Destinaire: 82/100  │ Gulshan Botnia: 76/100  │       │
│  │ 🏫 8/10  🏥 7/10        │ 🏫 7/10  🏥 6/10        │       │
│  │ 🚇 9/10  🛒 8/10        │ 🚇 7/10  🛒 8/10        │       │
│  └─────────────────────────┴─────────────────────────┘       │
│                                                               │
│  💰 Financial Comparison                                      │
│  ┌─────────────────────────┬─────────────────────────┐       │
│  │ Fair Value: ₹74L (4% ↑) │ Fair Value: ₹70L (3% ↑) │       │
│  │ EMI (20yr): ₹58,400/mo  │ EMI (20yr): ₹55,300/mo  │       │
│  │ Rental Yield: 2.8%      │ Rental Yield: 3.1%      │       │
│  │ 5yr ROI: ~40%           │ 5yr ROI: ~35%           │       │
│  └─────────────────────────┴─────────────────────────┘       │
│                                                               │
│  🤖 AI Verdict: "ATS Destinaire offers better location and   │
│  growth potential. Gulshan Botnia is better value for money   │
│  with higher rental yield. For a family, ATS edges ahead."   │
│                                                               │
│  [📍 ATS on Maps]  [📍 Gulshan on Maps]  [🔙 Back to Chat]   │
└───────────────────────────────────────────────────────────────┘
```

### Map View Details

- Built with **Folium** (free, uses OpenStreetMap tiles)
- Each property = a colored pin on the map
- **Clicking a pin** shows a popup with: name, price, BHK, area
- **📍 Directions button** on each card opens Google Maps:
  ```
  https://www.google.com/maps/dir/?api=1&destination={lat},{lng}
  ```
  This opens Google Maps with directions from user's current location to the property.

---

## 📊 Data Pipeline

### What Data We Scrape

```
Property Listings (per city):
├── Property name / Project name
├── Builder / Developer name
├── Price (₹) & Price per sqft
├── BHK configuration
├── Carpet area / Super built-up area
├── Location: locality, sub-locality, city
├── Latitude & Longitude (for map pins)
├── Amenities list
├── Possession status & date
├── RERA registration ID
├── Property description
├── Number of floors / units
├── Age of property
└── Listing URL (source reference)
```

### Scraping Sources

| Source | What We Get | Method |
|--------|------------|--------|
| **99acres.com** | Listings, prices, specs | BeautifulSoup / Playwright |
| **MagicBricks.com** | Listings, prices, specs | BeautifulSoup / Playwright |
| **Housing.com** | Listings, photos, details | BeautifulSoup / Playwright |
| **OpenStreetMap** | Schools, hospitals, transit, parks | Overpass API (free, no key) |
| **Builder websites** | Brochures, floor plans | Manual PDF download |

### Data Ingestion Pipeline

```
Step 1: Scrape  →  Raw HTML/JSON per listing
Step 2: Parse   →  Extract structured fields (JSON/CSV)
Step 3: Clean   →  Normalize prices, areas, locations
Step 4: Enrich  →  Add lat/lng (geocoding), nearby amenities
Step 5: Chunk   →  Create text chunks for RAG
Step 6: Embed   →  Generate embeddings via Gemini
Step 7: Store   →  Insert into ChromaDB with metadata
```

### ChromaDB Document Structure

```python
# Each property becomes a document in ChromaDB
{
    "id": "prop_blr_001",
    "document": "Prestige Lakeside Habitat - 3BHK apartment in Whitefield, 
                 Bangalore. 1450 sqft carpet area priced at ₹92,00,000 
                 (₹6,344/sqft). East-facing unit on 12th floor. Amenities 
                 include swimming pool, gym, clubhouse, children's play 
                 area. RERA registered. Possession: June 2027.",
    "metadata": {
        "city": "bangalore",
        "locality": "whitefield",
        "price": 9200000,
        "price_per_sqft": 6344,
        "bhk": 3,
        "area_sqft": 1450,
        "builder": "Prestige Group",
        "possession": "2027-06",
        "rera_id": "PRM/KA/RERA/...",
        "latitude": 12.9698,
        "longitude": 77.7500,
        "amenities": "pool,gym,clubhouse,playground",
        "property_type": "apartment",
        "source_url": "https://99acres.com/..."
    }
}
```

---

## 📁 Project Folder Structure

```
findhome-ai/
│
├── app.py                      # Streamlit entry point
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variable template
├── .gitignore
├── README.md
│
├── config/
│   └── settings.py             # App configuration, constants
│
├── auth/
│   ├── __init__.py
│   ├── auth_manager.py         # Login, signup, session management
│   ├── google_oauth.py         # Google Sign-In logic
│   └── password_utils.py       # Hashing, validation
│
├── agents/
│   ├── __init__.py
│   ├── coordinator.py          # LangGraph orchestrator
│   ├── scout.py                # Property search agent
│   ├── area_analyst.py         # Neighborhood scoring agent
│   ├── finance.py              # Financial analysis agent
│   └── tools/
│       ├── __init__.py
│       ├── property_search.py  # ChromaDB search tool
│       ├── amenity_finder.py   # OSM Overpass tool
│       ├── emi_calculator.py   # EMI calculation tool
│       └── price_comparator.py # Comparable sales tool
│
├── rag/
│   ├── __init__.py
│   ├── embeddings.py           # Gemini embedding wrapper
│   ├── vectorstore.py          # ChromaDB setup & queries
│   └── chunker.py              # Text chunking logic
│
├── data/
│   ├── scrapers/
│   │   ├── __init__.py
│   │   ├── scraper_99acres.py  # 99acres scraper
│   │   ├── scraper_magicbricks.py
│   │   ├── scraper_housing.py
│   │   └── run_scraper.py      # CLI to run all scrapers
│   ├── processors/
│   │   ├── __init__.py
│   │   ├── cleaner.py          # Data cleaning & normalization
│   │   ├── geocoder.py         # Add lat/lng to listings
│   │   └── enricher.py         # Add nearby amenities
│   ├── ingestion.py            # Full pipeline: scrape → embed → store
│   └── raw/                    # Raw scraped data (gitignored)
│       ├── delhi/
│       ├── bangalore/
│       ├── hyderabad/
│       └── noida/
│
├── database/
│   ├── __init__.py
│   ├── db.py                   # SQLite connection & setup
│   ├── models.py               # User, Favorite, SearchHistory models
│   └── findhome.db             # SQLite database file (gitignored)
│
├── ui/
│   ├── __init__.py
│   ├── components/
│   │   ├── chat_panel.py       # Chat UI component
│   │   ├── property_card.py    # Property listing card
│   │   ├── map_view.py         # Folium map with pins
│   │   ├── filters.py          # Traditional filter sidebar
│   │   └── comparison_page.py  # Comparison page generator
│   ├── pages/
│   │   ├── login.py            # Login / Signup page
│   │   ├── main.py             # Main app page
│   │   ├── favorites.py        # My Favorites page
│   │   ├── history.py          # Search History page
│   │   └── compare.py          # Comparison page (dynamic)
│   └── styles/
│       └── custom.css          # Custom Streamlit styling
│
├── utils/
│   ├── __init__.py
│   ├── google_maps.py          # Google Maps link generator
│   └── formatters.py           # Price formatting, score display
│
└── chroma_db/                  # ChromaDB persistent storage (gitignored)
    └── ...
```

---

## 📦 Dependencies (requirements.txt)

```
# Core
streamlit>=1.30.0
python-dotenv>=1.0.0

# LLM & RAG
langchain>=0.3.0
langgraph>=0.2.0
langchain-google-genai>=2.0.0
chromadb>=0.5.0

# Auth
bcrypt>=4.1.0

# Data & Scraping
beautifulsoup4>=4.12.0
playwright>=1.40.0
requests>=2.31.0
pandas>=2.1.0

# Maps & UI
folium>=0.15.0
streamlit-folium>=0.17.0

# Utilities
pydantic>=2.5.0
```

---

## 🚀 Build Phases

### Phase 1: Foundation (Week 1)
- [ ] Set up project structure & GitHub repo
- [ ] Configure Gemini API key
- [ ] Set up ChromaDB & SQLite
- [ ] Build the data scraper for one source (99acres)
- [ ] Create the RAG ingestion pipeline (scrape → chunk → embed → store)
- [ ] Test basic semantic search over listings

### Phase 2: Scout Agent (Week 2)
- [ ] Build the Scout Agent with LangGraph
- [ ] Natural language query → structured filter extraction
- [ ] Semantic search + metadata filtering
- [ ] Result ranking with match % and reasoning
- [ ] Basic Streamlit chat UI with property cards

### Phase 3: Area Analyst Agent (Week 3)
- [ ] Integrate OpenStreetMap Overpass API
- [ ] Build neighborhood scoring logic (schools, hospitals, transit, etc.)
- [ ] Build the Area Analyst agent
- [ ] Add livability scorecard to property cards
- [ ] Wire into Coordinator (Scout → Area Analyst pipeline)

### Phase 4: Finance Agent (Week 4)
- [ ] Build comparable sales tool
- [ ] Build EMI calculator tool
- [ ] Build price trend analysis
- [ ] Build the Finance Agent
- [ ] Add financial summary to property cards
- [ ] Wire into Coordinator

### Phase 5: UI Polish + Features (Week 5)
- [ ] Add map view with Folium (pins, popups, Google Maps links)
- [ ] Add traditional filters (BHK, price, locality, sort)
- [ ] Build comparison page with shareable link
- [ ] Add login/signup (email + password)
- [ ] Add Google Sign-In (if straightforward, else defer)
- [ ] Add favorites & search history pages

### Phase 6: Multi-City + Deploy (Week 6)
- [ ] Scrape data for all 4 cities (Delhi, Bangalore, Hyderabad, Noida)
- [ ] Add city selector in UI
- [ ] Final testing & bug fixes
- [ ] Deploy to Streamlit Cloud
- [ ] Write README with demo GIF

---

## 🔮 V2 Roadmap (Future)

| Feature | Description |
|---------|-------------|
| 🏘️ Tour Guide Agent | Q&A over brochures and floor plans |
| 🤝 Negotiation Coach | Deal strategy based on market data |
| 📍 Auto-detect Location | Browser geolocation for nearby listings |
| 🔔 Price Drop Alerts | Notify when shortlisted property prices change |
| 🔄 Auto Data Refresh | Scheduled scraping (weekly/monthly) |
| 📄 PDF Export | Download property reports |
| 🔗 Shareable Links | Share comparison with family |
| 🌐 Hindi Support | Bilingual interface |
| 📱 Mobile App | React Native or Flutter wrapper |

---

## ⚠️ Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|-----------|
| Scraping sites block you | No data | Use Playwright (renders JS), rotate headers, respect rate limits |
| Scraping ToS violation | Legal risk | Portfolio project is low risk; for commercial, use official APIs |
| Gemini free tier rate limits | Slow responses at 15 RPM | Add retry logic, cache frequent queries |
| ChromaDB size on Streamlit Cloud | App crashes if too large | Keep < 50K documents, compress metadata |
| Stale data | Wrong prices shown | Show "last updated" date, manual refresh |
| SQLite concurrency | Errors with multiple users | Fine for < 100 users; upgrade to Supabase if needed |
| Google OAuth complexity | Delays V1 | Build email auth first, add Google later |

---

> [!IMPORTANT]
> This blueprint is a **living document**. We'll update it as we build and make decisions. No code has been written yet — this is purely the plan.

---

## ✅ Decisions Locked In

| Decision | Choice |
|----------|--------|
| Project Name | FindHome AI |
| Cities | New Delhi, Bangalore, Hyderabad, Noida |
| Agent Framework | LangGraph |
| LLM | Google Gemini (free tier) |
| Vector DB | ChromaDB (embedded) |
| Database | SQLite |
| Hosting | Streamlit Cloud |
| Auth | Email+Password + Google OAuth (optional) |
| Data Source | Web scraping (manual refresh) |
| Map | Folium (OpenStreetMap) + Google Maps links |
| Language | English |
| V1 Agents | Scout, Area Analyst, Finance |
| V2 Agents | Tour Guide, Negotiation Coach |
| V1 Features | Chat, listings, map, filters, comparison page, favorites, history |
| V2 Features | Auto-location, alerts, auto-refresh, export |
