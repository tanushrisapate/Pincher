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

**Pincher** is a luxury wardrobe intelligence platform designed to eliminate daily decision fatigue. Unlike generic generative fashion tools that hallucinate unattainable clothes, **Pincher recommends outfits synthesized 100% from your real uploaded wardrobe items**, styled by **Google Gemini (`google-genai`) Structured Outputs** with a deterministic **rule-based fallback**, attuned to **live climate conditions**, **fashion color harmony rules**, and **occasion/vibe prompts**.

Built on an editorial **#FAF9F6 off-white lookbook canvas** with **Balanced Gold** accents (`#B8860B`, `#D4AF37`), Pincher features a **DeepFashion2 4-class ONNX inference engine**, precision **dominant color extraction**, a **FastAPI backend**, and **PostgreSQL 17** persistence.

---

## 💎 Key Features

### 1. Gemini AI Stylist & 100% Wardrobe-Grounded Outfits
* **Gemini Structured Outputs (`google-genai`)**: Generates 2–3 curated outfits (`outfit_name`, `stylist_note`, and validated `item_ids`) strictly grounded in your PostgreSQL `wardrobe_items` using `gemini-3.5-flash-lite` / `gemini-2.5-flash`.
* **Automatic Rule-Based Fallback**: If `GEMINI_API_KEY` is missing, times out, or errors, `/api/outfits/recommend` seamlessly falls back to the multi-tier rule-based engine:
  * **Color Harmony**: Evaluates Complementary, Monochromatic, Analogous, and Neutral Accent palettes in HSL/RGB space.
  * **Weather Suitability**: Adapts to live temperature, wind, and precipitation (`<18°C` enforces warm outerwear/knits and excludes shorts/sandals).
  * **Occasion & Day Planning**: Supports custom occasion/vibe prompts, quick chips (*College, Office, Casual, Party, Rainy Day*), and day-of-week style profiles.
* **Visual Lookbook Collage Cards**: Pairs real garment images in `3:4` `object-contain` frames with `outfit_name`, `stylist_note` callouts, `AI Stylist · Gemini` / `Smart Match` badges, pulsing skeleton loaders, and one-click look saving.

### 2. 📸 DeepFashion2 4-Class AI Vision Engine
* **4-Category Taxonomy**: `0: bottoms`, `1: dresses`, `2: outerwear`, `3: tops` via validated MobileNetV3-Small ONNX (`pincher_4class_small_v1.onnx` on FastAPI `/api/classify` + self-contained `pincher_4class_small_v1_web.onnx` in `frontend/public/models/`).
* **Proven Performance**: 81.50% held-out test accuracy, 81.42% Macro-F1 on DeepFashion2 benchmark, and 100% PyTorch-to-ONNX prediction parity.
* **Lookbook Wardrobe Grid**: Filter pills (`All`, `Tops`, `Bottoms`, `Outerwear`, `Dresses`) with live item counts, `3:4` image frames, dominant color swatch dots, and search.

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
    User([User Device / Browser]) -->|HTTPS / Next.js 15| Frontend[Lookbook UI & Weather Pill :3000]
    Frontend -->|Color Analysis| ColorEngine[Canvas Dominant Color Extractor]
    
    Frontend -->|BFF API Proxy| APIRoutes[Next.js API Route Handlers]
    APIRoutes -->|Direct Wardrobe & Profile CRUD| DB[(PostgreSQL 17 Database)]
    APIRoutes -->|Forward Classify / Outfits / Weather| Backend[FastAPI Intelligence Engine :8000]
    
    Backend -->|Classify Router| Classifier[ONNX Runtime CPU 4-Class Classifier]
    Backend -->|Outfits Router| AIStylist[Gemini AI Stylist via google-genai]
    AIStylist -->|Fallback on Missing Key / Error| Recommender[Rule-Based Outfit Recommender]
    Backend -->|Weather Router| WeatherAPI[Open-Meteo Live API + OSM Geocoding]
    
    AIStylist --> DB
    Recommender --> DB
```

---

## 🛠️ Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | [Next.js 15](https://nextjs.org/) (App Router), React 19, [Tailwind CSS v4](https://tailwindcss.com/), [Framer Motion](https://www.framer.com/motion/), Lucide Icons |
| **AI Stylist & ML** | [Google Gemini (`google-genai`)](https://ai.google.dev/) Structured Outputs, [ONNX Runtime](https://onnxruntime.ai/), PyTorch, MobileNetV3-Small (DeepFashion2) |
| **Backend API** | [FastAPI](https://fastapi.tiangolo.com/), Python 3.13, Uvicorn, Pydantic v2, HTTPX |
| **Database** | [PostgreSQL 17](https://www.postgresql.org/), `pg` Node driver & `psycopg2` Python connection pooling |
| **Authentication** | JSON Web Tokens (`PyJWT` / `jsonwebtoken`), Bcrypt password hashing, Built-in Demo User (`Tani`) |
| **External APIs** | [Open-Meteo Weather & Geocoding API](https://open-meteo.com/), OpenStreetMap Nominatim Reverse Geocoding |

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

Create `.env` in `backend/` (see `backend/.env.example`):
```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/pincher_db
PGHOST=localhost
PGPORT=5432
PGUSER=postgres
PGPASSWORD=YOUR_PASSWORD
PGDATABASE=pincher_db
REVERSE_GEOCODER_URL=https://nominatim.openstreetmap.org/reverse
JWT_SECRET=your_super_secure_jwt_secret_key_2026
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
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

### 5. Automated Testing & Verification

Run the backend unit/integration tests and frontend lint/build checks:
```powershell
pytest tests/test_ai_stylist.py tests/test_backend_classifier.py
npm --prefix frontend run lint
npm --prefix frontend run build
```

You can also run the Playwright end-to-end verification and 100-image upload stress tests (with both servers running):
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

### 👗 Wardrobe Catalog & Classification
* `POST   /api/classify` — Predict clothing category (`tops`, `bottoms`, `dresses`, `outerwear`) from an uploaded garment image
* `GET    /api/wardrobe` — List user's wardrobe items with category (`tops`, `bottoms`, `dresses`, `outerwear`) & search filters
* `POST   /api/wardrobe` — Digitize and store a new wardrobe piece
* `GET    /api/wardrobe/{id}` — Fetch details for a specific item
* `PUT    /api/wardrobe/{id}` — Update garment metadata
* `DELETE /api/wardrobe/{id}` — Remove item from wardrobe

### 🪄 AI Outfit Recommendations
* `POST   /api/outfits/recommend` — Generate 2–3 Gemini AI Stylist looks (`outfit_name`, `stylist_note`, validated `item_ids`) from real pieces using occasion/prompt + weather, with automatic rule-based fallback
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
| **Champagne Accent** | `#D4AF37` | Hover highlights, gradient transitions, badge borders |
| **Dark Gold** | `#8C6212` | Text emphasis, high-contrast badges |
| **Obsidian Black** | `#1C1917` / `#111111` | Primary text, active filter pills, high-contrast headers |
| **Lookbook Canvas** | `#FAF9F6` | Off-white ambient background and garment frames |
| **Crisp Card & Border** | `#FFFFFF` / `#EAE7E0` | Elevated lookbook cards and subtle hairline borders |

---

## 📄 License

Distributed under the **MIT License**. See `LICENSE` for more information.

---

<div align="center">
  <sub>Crafted with precision for effortless elegance. © 2026 Pincher.</sub>
</div>
