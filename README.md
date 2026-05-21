# 🎬 Meeting Recap - AI-Powered Meeting Summarizer

Upload a meeting video → Get a structured recap with Objective, Key Discussion, Decisions, Action Items, and Open Issues.

## 🏗 Architecture

```
Project_meeting/
├── backend/                 # FastAPI backend
│   ├── app/
│   │   ├── main.py         # FastAPI app entry point
│   │   ├── config.py        # Configuration & env vars
│   │   ├── models.py        # Pydantic models
│   │   ├── routers/
│   │   │   ├── upload.py    # POST /api/upload
│   │   │   ├── process.py   # POST /api/process
│   │   │   └── result.py    # GET /api/result/{id} + downloads
│   │   ├── services/
│   │   │   ├── audio_extractor.py   # FFmpeg audio extraction
│   │   │   ├── transcriber.py       # OpenAI/Groq Whisper transcription
│   │   │   ├── summarizer.py        # GPT summarization
│   │   │   └── processor.py         # Pipeline orchestrator
│   │   └── utils/
│   │       └── logger.py    # Logging config
│   ├── requirements.txt
│   └── .env.example
├── frontend/                # React frontend
│   ├── public/
│   ├── src/
│   │   ├── App.js           # Main app component
│   │   ├── App.css          # Styles
│   │   ├── api.js           # API service
│   │   ├── index.js         # Entry point
│   │   └── components/
│   │       ├── VideoUpload.js
│   │       ├── ProgressBar.js
│   │       ├── RecapDisplay.js
│   │       └── DownloadButtons.js
│   └── package.json
└── docker-compose.yml
```

## 🔄 System Flow

1. **Upload** → User uploads video (.mp4, .mov, max 2GB)
2. **Extract Audio** → FFmpeg converts video → .mp3
3. **Transcribe** → Groq Whisper API (free) or OpenAI Whisper API (supports Thai & English)
4. **Summarize** → OpenRouter LLM or OpenAI GPT generates structured recap
5. **Display** → Frontend shows recap with Copy & Download options

### Provider Options

| Provider | Transcription | Summarization | Cost |
|----------|--------------|---------------|------|
| **OpenAI** | OpenAI Whisper | OpenAI GPT-4o | Paid (both) |
| **OpenRouter** | Groq Whisper (free) | OpenRouter LLM | Free transcription + paid summarization |

> 💡 **Tip**: Use OpenRouter + Groq for the most cost-effective setup. Groq provides free Whisper transcription, and OpenRouter gives access to many LLMs.

## 🚀 Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js 18+**
- **FFmpeg** installed on your system
- **API Keys** (depending on your chosen provider):
  - **OpenAI**: OpenAI API key (for both transcription & summarization)
  - **OpenRouter + Groq**: OpenRouter API key + free Groq API key

### 1. Install FFmpeg

**macOS:**
```bash
brew install ffmpeg
```

**Ubuntu/Debian:**
```bash
sudo apt update && sudo apt install ffmpeg
```

**Windows:**
Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add your API keys:
# For OpenAI: OPENAI_API_KEY=sk-your-actual-key-here
# For OpenRouter + Groq: GROQ_API_KEY=gsk_your-key (free at https://console.groq.com)

# Start the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm start
```

The app will open at **http://localhost:3000**

### 4. Using Docker Compose (Alternative)

```bash
# Start both services
docker-compose up --build

# Backend: http://localhost:8000
# Frontend: http://localhost:3000
```

## 📡 API Usage

### Upload Video

```bash
curl -X POST http://localhost:8000/api/upload \
  -F "file=@meeting.mp4"
```

Response:
```json
{
  "file_id": "a1b2c3d4-...",
  "filename": "meeting.mp4",
  "file_size": 52428800,
  "message": "File uploaded successfully. Use POST /api/process to start processing."
}
```

### Process Video

```bash
curl -X POST http://localhost:8000/api/process \
  -H "Content-Type: application/json" \
  -d '{"file_id": "a1b2c3d4-..."}'
```

Response:
```json
{
  "file_id": "a1b2c3d4-...",
  "status": "uploaded",
  "message": "Processing started. Use GET /api/result/{file_id} to check progress."
}
```

### Get Result

```bash
curl http://localhost:8000/api/result/a1b2c3d4-...
```

Response:
```json
{
  "file_id": "a1b2c3d4-...",
  "status": "completed",
  "recap": {
    "objective": "Discuss Q3 roadmap priorities",
    "key_discussion": ["Budget allocation", "Timeline concerns"],
    "decisions": ["Approve new hiring plan"],
    "action_items": [
      {"owner": "John", "task": "Submit budget proposal", "due_date": "2026-05-20"}
    ],
    "open_issues": ["Vendor selection pending"]
  },
  "transcript": "Full transcript text...",
  "error": null,
  "created_at": "2026-05-15T10:00:00",
  "completed_at": "2026-05-15T10:05:00"
}
```

### Download Recap

```bash
# As text
curl -O http://localhost:8000/api/result/a1b2c3d4-.../download/text

# As PDF
curl -O http://localhost:8000/api/result/a1b2c3d4-.../download/pdf
```

## 🧠 Summarization Prompt

The system uses the following prompt for GPT-4o:

```
คุณคือ Business Analyst มืออาชีพ

ให้สรุปการประชุมจาก transcript นี้ โดย:
- ใช้ bullet point
- concise และชัดเจน
- แยก Decision ออกจาก Discussion
- Action Items ต้องมี: Owner, Task, Due Date

Output format:
- Objective
- Key Discussion
- Decisions
- Action Items [Owner] - [Task] - [Due Date]
- Open Issues
```

## ⚠️ Edge Cases Handled

| Scenario | Behavior |
|----------|----------|
| No audio in video | Returns error: "Video contains no audio" |
| Unclear audio | Still attempts transcription & summarization |
| Long transcript (>12K chars) | Chunks text, summarizes each, then combines |
| No action items found | AI infers action items from context |
| Large files (>25MB audio) | Splits audio into segments for Whisper API |

## 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18 |
| Backend | Python FastAPI |
| AI - Transcription | Groq Whisper API (free) / OpenAI Whisper API |
| AI - Summarization | OpenRouter LLMs / OpenAI GPT-4o |
| Audio Processing | FFmpeg |
| PDF Generation | ReportLab |

## 📄 Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | ✅* | - | Your OpenAI API key (required if using OpenAI provider) |
| `GROQ_API_KEY` | ✅** | - | Your Groq API key (required if using OpenRouter provider). Free at https://console.groq.com |
| `WHISPER_MODEL` | ❌ | `whisper-1` | OpenAI Whisper model name |
| `GROQ_WHISPER_MODEL` | ❌ | `whisper-large-v3` | Groq Whisper model name |
| `GPT_MODEL` | ❌ | `gpt-4o` | GPT model for summarization |
| `OPENROUTER_MODEL` | ❌ | `google/gemini-2.5-flash` | OpenRouter model for summarization |
| `FFMPEG_PATH` | ❌ | `ffmpeg` | Path to FFmpeg binary |

\* Required when using OpenAI as the provider
\** Required when using OpenRouter as the provider (Groq provides free Whisper transcription)

## 📜 License

MIT
