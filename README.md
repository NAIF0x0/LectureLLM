# Lecture LLM

> **Offline-first AI knowledge engine for students.**
> Record lectures → transcribe → embed → search → RAG.

---

## Features

| Feature | Technology |
|---|---|
| Live audio capture | FFmpeg (WASAPI / PulseAudio / AVFoundation) |
| Near-realtime transcription | whisper.cpp (subprocess) |
| Semantic search | Ollama embeddings + cosine similarity |
| RAG Q&A | Ollama chat (llama3.2 or any local model) |
| Structured summaries | Ollama chat |
| Persistence | SQLite + SQLAlchemy (async) |
| Internal API | FastAPI + uvicorn |
| Desktop GUI | PySide6 |
| Fully offline | ✅ No cloud dependencies |

---

## Prerequisites

### 1. Python 3.11+

```bash
python --version   # must be ≥ 3.11
```

### 2. FFmpeg

```bash
# Windows (via Chocolatey)
choco install ffmpeg

# macOS
brew install ffmpeg

# Ubuntu
apt install ffmpeg
```

### 3. whisper.cpp

Build from source:

```bash
git clone https://github.com/ggerganov/whisper.cpp
cd whisper.cpp
make -j$(nproc)
# Download model
bash models/download-ggml-model.sh base.en
# Move binary and model to a known location
cp main /usr/local/bin/whisper-cli          # Linux/macOS
cp models/ggml-base.en.bin ~/lecture_llm_data/models/
```

On Windows: compile with MSVC or MinGW, place `main.exe` on PATH.

### 4. Ollama

```bash
# Install Ollama: https://ollama.com
ollama pull llama3.2          # chat model
ollama pull nomic-embed-text  # embedding model
ollama serve                  # starts the local API
```

---

## Installation

```bash
git clone <repo>
cd lecture-llm
pip install -e ".[dev]"      # development install
```

Or using `uv`:

```bash
uv sync
```

---

## Configuration

```bash
cp .env.example .env
# Edit .env — at minimum set WHISPER_MODEL_PATH if non-default
```

---

## Running

```bash
# Full app (API + GUI)
lecture-llm

# API server only (headless / scripting)
lecture-llm api --port 8765

# Direct Python
python -m lecture_llm.main
```

---

## Project Structure

```
lecture_llm/
├── core/                   # Domain models, interfaces, events, exceptions
│   ├── domain.py           # Pydantic domain objects (Lecture, TranscriptChunk, …)
│   ├── interfaces.py       # Protocol interfaces for all adapters
│   ├── events.py           # In-process async event bus
│   └── exceptions.py       # Domain + infrastructure exceptions
│
├── application/            # Use cases (no I/O, depends on interfaces)
│   ├── lecture_service.py  # Lecture CRUD
│   ├── pipeline.py         # Real-time recording pipeline
│   ├── summary_service.py  # Summary generation
│   └── rag_service.py      # RAG query pipeline
│
├── infrastructure/         # Concrete adapters
│   ├── audio/capture.py    # FFmpeg audio capture
│   ├── whisper/client.py   # whisper.cpp subprocess wrapper
│   ├── ollama/client.py    # Ollama HTTP client (chat + embed)
│   └── persistence/        # SQLAlchemy models + repositories
│       ├── database.py
│       ├── models.py
│       └── repositories.py
│
├── api/                    # FastAPI internal layer
│   ├── app.py              # Application factory
│   ├── deps.py             # Dependency injection
│   ├── schemas.py          # Request/response Pydantic models
│   └── routes/
│       ├── lectures.py
│       ├── transcripts.py
│       └── rag.py
│
├── ui/                     # PySide6 desktop GUI
│   ├── workers/
│   │   └── recording_worker.py   # QThread wrapping asyncio pipeline
│   └── views/
│       ├── main_window.py
│       ├── lecture_panel.py
│       ├── transcript_panel.py
│       └── rag_panel.py
│
├── config/settings.py      # Pydantic-settings configuration
├── logging_config.py       # Structured logging setup
└── main.py                 # CLI entry point
```

---

## Real-Time Pipeline

```
FFmpeg (20s chunks)
      │  AudioChunkReady (asyncio.Queue)
      ▼
TranscriptionWorker  ←  whisper.cpp subprocess
      │  TranscriptChunk saved to SQLite
      │  TranscriptionComplete event → UI
      ▼ (asyncio.Queue)
EmbeddingWorker  ←  Ollama /api/embed
      │  Embedding saved to SQLite
      │  EmbeddingComplete event
      ▼
    SQLite (WAL mode)
```

---

## RAG Query Flow

1. Embed user query with `nomic-embed-text`
2. Cosine similarity search over all chunk embeddings
3. Top-K chunks injected into prompt as context
4. `llama3.2` generates a grounded answer with citations
5. Response + source chunks returned to UI

---

## Running Tests

```bash
pytest tests/ -v
```

---

## Error Handling Strategy

| Scenario | Behaviour |
|---|---|
| FFmpeg not found | `AudioCaptureError` raised, displayed in status bar |
| whisper.cpp fails on chunk N | Chunk marked FAILED, pipeline continues |
| Ollama offline | `OllamaUnavailableError` → HTTP 503, UI shows graceful message |
| Model not pulled | `ModelNotFoundError` → clear user message with fix command |
| DB write fails | Logged + event published, no crash |
| UI worker crash | `recording_error` signal → status bar message |

---

## License

MIT
