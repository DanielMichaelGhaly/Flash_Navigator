# ⚡ Flash Navigator

> **See, Hear, and Speak** — A voice-controlled web automation agent powered by Gemini 2.5 Flash.

Flash Navigator translates spoken commands like _"Open Amazon and browse bicycles"_ into a fluid sequence of browser actions. It sees the screen via screenshots + accessibility trees, hears through real-time STT, acts with Playwright, and speaks back through TTS — all in a live, context-aware loop.

---

## 🏗️ System Architecture

```mermaid
graph TB
    subgraph Frontend ["⚡ Next.js Frontend (Cloud Run)"]
        MIC[🎤 MicButton<br/>MediaRecorder<br/>Opus/WebM]
        VP[🖥️ BrowserViewport<br/>Canvas]
        AL[📋 ActionLog<br/>Timeline]
        SB[📊 StatusBar]
    end

    subgraph Backend ["🐍 FastAPI Backend (Cloud Run)"]
        WS["/ws WebSocket<br/>Orchestrator"]

        subgraph Agent ["🧠 Gemini Agent"]
            GA[GeminiAgent<br/>plan_next_action]
            PT[Prompt Templates<br/>System Prompt]
            AS[ActionSchema<br/>Pydantic Models]
        end

        subgraph Browser ["🌐 Browser Engine"]
            PE[Playwright<br/>Chromium]
            DP[DOM Parser<br/>A11y Tree Pruning]
            EX[ActionExecutor<br/>Fallback Locators]
        end

        subgraph Audio ["🔊 Audio Pipeline"]
            STT[Google Cloud<br/>Speech-to-Text v2<br/>WEBM_OPUS]
            TTS[Google Cloud<br/>Text-to-Speech<br/>OGG_OPUS]
        end

        subgraph State ["💾 State"]
            FS[Google Cloud<br/>Firestore<br/>Session Memory]
        end
    end

    subgraph GCP ["☁️ Google Cloud"]
        GEMINI[Gemini 2.5 Flash<br/>GenAI SDK]
    end

    MIC -->|Opus/WebM chunks| WS
    WS -->|Audio stream| STT
    STT -->|Transcript| WS
    WS -->|Screenshot + A11y + Intent| GA
    GA -->|Multimodal prompt| GEMINI
    GEMINI -->|Function call JSON| GA
    GA -->|ActionSchema| EX
    EX -->|Playwright calls| PE
    PE -->|New screenshot<br/>ON STATE CHANGE| WS
    PE -->|A11y snapshot| DP
    DP -->|Pruned tree JSON| GA
    WS -->|Action description| TTS
    TTS -->|OGG/Opus audio| WS
    WS -->|Base64 JPEG| VP
    WS -->|Action steps| AL
    WS -->|Phase updates| SB
    WS -->|TTS audio binary| MIC
    WS -->|Session data| FS

    style Frontend fill:#1e1b4b,stroke:#6366f1,color:#e2e8f0
    style Backend fill:#0f172a,stroke:#22c55e,color:#e2e8f0
    style Agent fill:#1e1b4b,stroke:#818cf8,color:#e2e8f0
    style Browser fill:#172554,stroke:#3b82f6,color:#e2e8f0
    style Audio fill:#1c1917,stroke:#f59e0b,color:#e2e8f0
    style State fill:#14532d,stroke:#22c55e,color:#e2e8f0
    style GCP fill:#0c4a6e,stroke:#38bdf8,color:#e2e8f0
```

### Data Flow (Step by Step)

```
1. User speaks         → MicButton captures Opus/WebM via MediaRecorder
2. Audio chunks        → WebSocket binary frames → FastAPI /ws endpoint
3. STT streaming       → Google Cloud Speech-to-Text v2 → final transcript
4. Agent planning      → Gemini 2.5 Flash receives:
                           • JPEG screenshot (current viewport)
                           • Pruned accessibility tree (interactive elements)
                           • User intent + action history
                         → Returns: function_call (e.g. click_element)
5. Action execution    → ActionExecutor maps to Playwright call
                           • Fallback chain: a11y role → text → aria-label → title
6. State change        → New screenshot captured (JPEG quality 60)
                         → Sent to frontend via WebSocket
7. Narration           → Action description → Google Cloud TTS → OGG/Opus
                         → Streamed to frontend as binary WebSocket frame
8. Loop                → Steps 4–7 repeat until agent calls mark_done()
9. Persistence         → All actions logged to Firestore for audit/replay
```

---

## 📁 Project Structure

```
flash_navigator/
├── backend/                          # Python FastAPI backend
│   ├── app/
│   │   ├── main.py                   # FastAPI entrypoint + WebSocket orchestration
│   │   ├── agent/
│   │   │   ├── gemini_agent.py       # Gemini 2.5 Flash multimodal agent
│   │   │   ├── action_schema.py      # Pydantic action models (click, type, scroll…)
│   │   │   └── prompts.py            # System prompt + multimodal prompt builder
│   │   ├── audio/
│   │   │   ├── stt_stream.py         # Google Cloud STT v2 streaming (WEBM_OPUS)
│   │   │   └── tts_stream.py         # Google Cloud TTS (OGG_OPUS output)
│   │   ├── browser/
│   │   │   ├── engine.py             # Playwright Chromium lifecycle (multi-session)
│   │   │   ├── dom_parser.py         # Accessibility tree pruning (~4K tokens)
│   │   │   └── executor.py           # ActionSchema → Playwright (fallback locators)
│   │   ├── state/
│   │   │   └── firestore.py          # Firestore session/action CRUD
│   │   └── utils/
│   │       ├── config.py             # Pydantic Settings (.env loader)
│   │       └── retry.py              # Tenacity exponential backoff decorator
│   ├── Dockerfile                    # Multi-stage: Python + Playwright + Chromium
│   ├── requirements.txt
│   └── .env.example
├── frontend/                         # Next.js 14 frontend
│   ├── app/
│   │   ├── page.tsx                  # Main demo page (split layout)
│   │   ├── layout.tsx                # Root layout
│   │   ├── globals.css               # Tailwind + custom animations
│   │   └── components/
│   │       ├── MicButton.tsx          # Push-to-talk (MediaRecorder → Opus/WebM)
│   │       ├── BrowserViewport.tsx    # Live screenshot canvas
│   │       ├── ActionLog.tsx          # Step-by-step action timeline
│   │       └── StatusBar.tsx          # Phase indicator
│   ├── lib/
│   │   └── websocket.ts              # Custom useWebSocket React hook
│   ├── Dockerfile                    # Multi-stage: Node → standalone Next.js
│   ├── package.json
│   └── next.config.js
├── cloudbuild.yaml                   # GCP Cloud Build → Cloud Run deployment
├── docker-compose.yml                # Local development (backend + frontend)
├── .env.example                      # Environment variable template
├── .gitignore
└── README.md                         # ← You are here
```

---

## 🚀 Quick Start (Local Development)

### Prerequisites

- **Python 3.12+** and **Node.js 20+**
- **Docker** (optional, for containerized dev)
- A **Google Cloud** project with these APIs enabled:
  - Generative Language API (Gemini)
  - Cloud Speech-to-Text v2
  - Cloud Text-to-Speech
  - Cloud Firestore
- A **Google API Key** for Gemini

### Option A: Docker Compose (Recommended)

```bash
# 1. Clone and configure
cp .env.example .env
# Edit .env with your GOOGLE_API_KEY and GCP_PROJECT_ID

# 2. Start everything
docker compose up --build

# 3. Open the frontend
open http://localhost:3000
```

### Option B: Manual Setup

```bash
# ── Backend ──────────────────────────────────────────────────────────
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium --with-deps

# Copy and edit environment
cp .env.example .env
# Fill in GOOGLE_API_KEY, GCP_PROJECT_ID

# Start the backend
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload

# ── Frontend (new terminal) ──────────────────────────────────────────
cd frontend
npm install
npm run dev

# Open http://localhost:3000
```

---

## ☁️ Deploy to Google Cloud Run

### One-time setup

```bash
# Enable required APIs
gcloud services enable \
    run.googleapis.com \
    cloudbuild.googleapis.com \
    speech.googleapis.com \
    texttospeech.googleapis.com \
    firestore.googleapis.com

# Set your project
gcloud config set project YOUR_PROJECT_ID
```

### Deploy with Cloud Build

```bash
gcloud builds submit \
    --config=cloudbuild.yaml \
    --substitutions=_REGION=us-central1,_GOOGLE_API_KEY=your-api-key
```

### Manual deploy (without Cloud Build)

```bash
# Backend
cd backend
gcloud run deploy flash-navigator-backend \
    --source . \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 2Gi --cpu 2 \
    --concurrency 10 \
    --min-instances 1 \
    --timeout 300 \
    --set-env-vars "GOOGLE_API_KEY=xxx,BROWSER_HEADLESS=true"

# Frontend
cd ../frontend
gcloud run deploy flash-navigator-frontend \
    --source . \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 512Mi --cpu 1
```

---

## 🧠 How the "Visual Precision" Agent Works

1. **Screenshot** — Playwright captures a JPEG screenshot of the browser viewport.
2. **Accessibility Tree** — `page.accessibility.snapshot()` produces a structured tree of all elements with their ARIA roles and names.
3. **Pruning** — `DOMParser` keeps only interactive elements (buttons, links, inputs, etc.) and truncates to ~4K tokens.
4. **Multimodal Prompt** — The screenshot (as bytes) + pruned a11y tree (as JSON) + user intent + action history are sent to Gemini 2.5 Flash.
5. **Function Calling (mode=ANY)** — Gemini MUST return exactly one tool call: `click_element(role, name)`, `type_text(...)`, `navigate_to_url(...)`, etc.
6. **Grounded Execution** — The `ActionExecutor` maps the function call to a Playwright action, using a fallback locator chain for resilience.
7. **State-Change Screenshot** — A new screenshot is captured ONLY after an action executes (not on a timer), and sent to the frontend.

### Why this scores well on "Visual Precision"

- Elements are identified by **accessibility role + name** — not blind XY coordinates.
- The a11y tree provides **verifiable grounding** — every action can be traced to a specific element.
- The **fallback locator chain** (a11y → text → aria-label → title) handles dynamic web UIs gracefully.
- The agent sees the **actual screenshot** alongside structured data, combining vision and semantics.

---

## 🔧 Key Design Decisions

| Decision                               | Rationale                                                                                 |
| -------------------------------------- | ----------------------------------------------------------------------------------------- |
| **Gemini 2.5 Flash**                   | Best speed/cost for interactive agent loops. ~1s per call.                                |
| **Opus/WebM audio**                    | Native `MediaRecorder` output; Google STT v2 supports WEBM_OPUS natively. No transcoding. |
| **Screenshots on state change only**   | Avoids wasting bandwidth. Sent after each action, not on a timer.                         |
| **JPEG quality 60**                    | Good balance of clarity (~50KB per frame) vs. bandwidth.                                  |
| **Multi-session support**              | One Chromium instance, many `BrowserContext`s. `--concurrency 10` on Cloud Run.           |
| **Function calling mode=ANY**          | Forces the model to always return a structured action (never raw text).                   |
| **Manual dispatch (not auto-calling)** | Full control over the Playwright execution loop and error recovery.                       |
| **A11y tree pruning to ~4K tokens**    | Stays well within Gemini's context window while preserving interactive element info.      |
| **Tenacity retry decorator**           | Exponential backoff for transient Google API errors. 3 attempts default.                  |
| **Firestore session store**            | Audit trail for judges, session replay capability, Google Cloud Native.                   |

---

## 🏆 Competition Alignment

| Rubric Category (Weight)             | How Flash Navigator Scores                                                                                                      |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------- |
| **Innovation & Multimodal UX (40%)** | Live voice→action→narration loop. Not turn-based — continuous streaming. Visual Precision via a11y tree + screenshot grounding. |
| **Technical Implementation (30%)**   | Google Cloud Native: GenAI SDK, Cloud Run, Firestore, Cloud STT/TTS. Robust error handling, retry logic, fallback locators.     |
| **Demo & Presentation (30%)**        | Mermaid architecture diagram. Live frontend demo. Firestore audit trail for replay.                                             |

---

## 📄 License

MIT — Built for the competition. Good luck! ⚡
