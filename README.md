# Pincher — Haute Wardrobe Intelligence & AI Stylist

<div align="center">

![Pincher Banner](https://images.unsplash.com/photo-1490481651871-ab68de25d43d?auto=format&fit=crop&w=1200&q=80)

**An AI-Powered Wardrobe Intelligence Platform, 100% Grounded in Your Real Clothes.**

[![Next.js 15](https://img.shields.io/badge/Frontend-Next.js%2015%20App%20Router-black?style=for-the-badge&logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20(Python%203.13)-009688?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com/)
[![PostgreSQL 17](https://img.shields.io/badge/Database-PostgreSQL%2017-336791?style=for-the-badge&logo=postgresql)](https://www.postgresql.org/)
[![ONNX Runtime](https://img.shields.io/badge/ML%20Inference-DeepFashion2%20ONNX-005CED?style=for-the-badge&logo=onnx)](https://onnxruntime.ai/)
[![Tailwind CSS](https://img.shields.io/badge/Styling-Tailwind%20CSS-38B2AC?style=for-the-badge&logo=tailwind-css)](https://tailwindcss.com/)

[Features](#-key-features) • [Architecture](#-architecture) • [Getting Started](#-getting-started) • [API Documentation](#-api-endpoints) • [Tech Stack](#-tech-stack)

</div>

---

## 📖 Overview

**Pincher** is a luxury wardrobe intelligence platform designed to eliminate daily decision fatigue. Unlike generic generative fashion tools that hallucinate unattainable clothes, **Pincher recommends outfits synthesized 100% from your real uploaded wardrobe items**, attuned to **live climate conditions**, **fashion color harmony rules**, and **day-of-week style profiles**.

Built with a curated **Balanced Gold luxury design system** (`#B8860B`, `#D4AF37`, `#FAFAF9`), Pincher features a client-side **DeepFashion2 4-class ONNX inference engine**, precision **CIELAB color extraction**, a high-performance **FastAPI backend**, and **PostgreSQL 17** persistence.

---

## 💎 Key Features

### 1. 100% Wardrobe-Grounded Outfit Recommendation Engine
* **No Fake/Hallucinated Clothes**: Generates combinations composed strictly of pieces you actually own.
* **Multi-Tier Outfit Scoring**:
  * **Color Harmony (50%)**: Evaluates Complementary, Monochromatic, Analogous, and Neutral Accent palettes in HSL/RGB space.
  * **Weather Suitability (30%)**: Adapts to real-time temperature, wind, and precipitation probability (&lt;18°C enforces warm outerwear/knits and excludes shorts).
  * **Style Persona & Day Planning (20%)**: Tunes recommendations to your aesthetic (*Classic, Minimalist, Streetwear, Formal*) and daily routine (*Monday Focus $1.3\times$, Sunday Reset $0.5\times$).
* **AI Styling Rationale**: Delivers human-readable styling explanations with weather badges.

### 2. 📸 DeepFashion2 4-Class AI Vision Engine
* **Client-Side ONNX Web Inference**: Zero-GPU server overhead. Runs a validated MobileNetV3-Small model inside the browser via WebAssembly (`pincher_4class_small_v1_web.onnx`).
* **Strict 4-Category Taxonomy**:
  * `0`: **Bottoms**
  * `1`: **Dresses**
  * `2`: **Outerwear**
  * `3`: **Tops**
* **Proven Performance**: 81.50% held-out test accuracy, 81.42% Macro-F1 on DeepFashion2 benchmark.
* **Zero Fake Data**: The entire overview and wardrobe system is strictly driven by live database records and real user uploads.

### 3. 🎨 Precision Dominant Color Extraction
* **Background Masking**: Isolates the garment region and eliminates studio backdrops and neutral floor noise.
* **Perceived Luminance Detection**: Accurately recognizes dark shades (*Jet Black, Charcoal Black, Slate Grey*) without washing them out.
* **Luxury Palette Matching**: Automatically labels 20+ signature fashion hues (*Champagne Gold, Saddle Brown, Burgundy Wine, Emerald Forest Green, Navy Blue*).

### 4. 🌤️ Live Climate & Weather Advisory
* **Open-Meteo Live Integration**: Real-time GPS/City weather forecasts (Temperature, Feels Like, Humidity, Rain Probability).
* **Reverse Geocoding**: Localized city and neighborhood discovery via OpenStreetMap Nominatim with in-memory caching.
* **Automated Layering Rules**: Dynamic warnings when temperatures dip below 18°C or rise above 28°C.

### 5. 🛡️ PostgreSQL 17 + Local Caching
* **Relational Storage**: PostgreSQL 17 persistence for `users`, `wardrobe_items`, and `outfit_collections`.
* **Zero-Latency State**: Browser session and local storage prevent redundant geolocation lookups and API fetches.
* **Tested at Scale**: Verified via end-to-end 100-image real upload browser stress testing with 100% save and persistence success.

---

## 🏛️ Architecture

```mermaid
graph TD
    User([User Device / Browser]) -->|HTTPS / Next.js 15| Frontend[Frontend UI & ONNX Web Engine :3000]
    Frontend -->|Client-Side Inference| ONNX[4-Class MobileNetV3 ONNX Web Model]
    Frontend -->|Color Analysis| ColorEngine[Precision Luminance & CIELAB Extractor]
    
    Frontend -->|BFF API Proxy| APIRoutes[Next.js API Route Handlers]
    APIRoutes -->|Direct Wardrobe CRUD| DB[(PostgreSQL 17 Database)]
    APIRoutes -->|Forward Recommend Calls| Backend[FastAPI Intelligence Engine :8000]
    
    Backend -->|Auth Router| Security[Bcrypt + PyJWT Security Layer]
    Backend -->|Wardrobe Service| WardrobeService[Wardrobe Query Service]
    Backend -->|Outfits Router| Recommender[Multi-Constraint Recommendation Engine]
    Backend -->|Weather Router| WeatherAPI[Open-Meteo Live API + OSM Geocoding]
    
    Recommender --> WardrobeService
    WardrobeService --> DB
    Security --> DB
```

> **Interactive Architecture Diagram**: View the complete interactive specification in [`pincher_architecture.html`](pincher_architecture.html).

---

## 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | [Next.js 15](https://nextjs.org/) (App Router), React 19, [Tailwind CSS](https://tailwindcss.com/), [Framer Motion](https://www.framer.com/motion/), Lucide Icons |
| **Machine Learning** | [ONNX Runtime Web](https://onnxruntime.ai/), PyTorch, MobileNetV3-Small (DeepFashion2 Dataset) |
| **Backend API** | [FastAPI](https://fastapi.tiangolo.com/), Python 3.13, Uvicorn, Pydantic v2, HTTPX |
| **Database** | [PostgreSQL 17](https://www.postgresql.org/), `pg` Node driver & `psycopg2` Python connection pooling |
| **Authentication** | JSON Web Tokens (`PyJWT`), Bcrypt password hashing, Demo user support |
| **External APIs** | [Open-Meteo Weather API](https://open-meteo.com/), OpenStreetMap Nominatim Reverse Geocoding |

---

## 🚀 Getting Started

### Prerequisites
* **Node.js**: `v18.18+` or `v20+`
* **Python**: `3.10+` (Python `3.13` recommended)
* **PostgreSQL**: `v15+` (PostgreSQL `17` recommended)

---

### 1. Clone the Repository
```bash
git clone https://github.com/tanushrisapate/Pincher.git
cd Pincher
```

---

### 2. Configure Environment Variables

Create `.env` in `backend/`:
```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/pincher_db
PGHOST=localhost
PGPORT=5432
PGUSER=postgres
PGPASSWORD=YOUR_PASSWORD
PGDATABASE=pincher_db
JWT_SECRET=your_super_secure_jwt_secret_key_2026
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
DEBUG=True
PORT=8000
```

Create `.env.local` in `frontend/`:
```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/pincher_db
PGHOST=localhost
PGPORT=5432
PGUSER=postgres
PGPASSWORD=YOUR_PASSWORD
PGDATABASE=pincher_db
JWT_SECRET=your_super_secure_jwt_secret_key_2026
JWT_EXPIRES_IN=7d
PINCHER_API_URL=http://localhost:8000
```

---

### 3. Start the FastAPI Backend

```powershell
cd backend
pip install -r requirements.txt
python run.py
```
* Backend API: **`http://localhost:8000`**
* Interactive Swagger Docs: **`http://localhost:8000/docs`**

---

### 4. Start the Next.js Frontend

In a new terminal:
```powershell
cd frontend
npm install
npm run dev
```
* Open your browser at: **`http://localhost:3000`**

---

### 5. Automated Verification & Stress Testing

Run the automated test suite to verify the end-to-end 100-image upload and recommendation workflow:
```powershell
python scripts/verify_cleanup_and_inference.py
python scripts/run_stress_test_100.py
```

---

## 📡 API Endpoints

### 🔐 Authentication
* `POST /api/auth/signup` — Create a new account with style persona
* `POST /api/auth/login` — Authenticate and issue secure JWT cookie
* `GET  /api/auth/me` — Retrieve currently logged-in user profile
* `POST /api/auth/logout` — Clear session cookie

### 👗 Wardrobe Catalog
* `GET    /api/wardrobe` — List user's wardrobe items with category (`tops`, `bottoms`, `dresses`, `outerwear`) & search filters
* `POST   /api/wardrobe` — Digitize and store a new wardrobe piece
* `GET    /api/wardrobe/{id}` — Fetch details for a specific item
* `PUT    /api/wardrobe/{id}` — Update garment metadata
* `DELETE /api/wardrobe/{id}` — Remove item from wardrobe

### 🪄 AI Outfit Recommendations
* `POST   /api/outfits/recommend` — Generate weather, day-of-week & occasion attuned looks from real pieces
* `POST   /api/outfits/save` — Save outfit combination to personal lookbook
* `GET    /api/outfits/saved` — Retrieve all saved outfits with full item details
* `DELETE /api/outfits/{id}` — Delete outfit from saved lookbook
* `PATCH  /api/outfits/{id}/favorite` — Toggle outfit favorite status

### 🌤️ Weather & Climate
* `GET /api/weather/current` — Live temperature, humidity & sky conditions by coordinates
* `GET /api/weather/by-city` — Weather forecast by city name

---

## 🎨 Luxury Design Tokens

| Token | Hex Value | Role |
|---|---|---|
| **Primary Gold** | `#B8860B` | Primary CTAs, active highlights, key brand accents |
| **Champagne Accent** | `#D4AF37` | Secondary buttons, gradient transitions, badge borders |
| **Dark Gold** | `#8C6212` | Hover states, text emphasis, high-contrast badges |
| **Obsidian Black** | `#1C1917` / `#111111` | Primary text, executive cards, rich dark panels |
| **Luxury Background** | `#FAFAF9` / `#FAF8F5` | Ambient canvas, card containers, subtle borders |

---

## 📄 License

Distributed under the **MIT License**. See `LICENSE` for more information.

---

<div align="center">
  <sub>Crafted with precision for effortless elegance. © 2026 Pincher.</sub>
</div>
