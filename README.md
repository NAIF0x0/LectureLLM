# 🎓 Lecture LLM

> **Offline-first AI knowledge engine for students.**
> Record lectures → transcribe in real-time → ask questions → generate summaries. Everything runs locally, no internet required.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)

---

## ✨ Features

| Feature | Details |
|---|---|
| 🎙️ Live audio capture | Captures system audio (speakers/headphones) via WASAPI loopback |
| 📝 Real-time transcription | faster-whisper `large-v3` — supports Arabic, English, and 99+ languages |
| 🔍 Semantic search | Embeddings stored in SQLite, cosine similarity search |
| 🤖 Ask AI (RAG) | Answers from your lecture transcripts; falls back to general AI knowledge |
| 📄 Smart summaries | Brief / Detailed / Bullet Points / Study Guide |
| 💾 Fully offline | No cloud, no subscriptions, runs on your PC |
| 🖥️ Desktop GUI | Dark-themed PySide6 interface with RTL (Arabic) support |

---

## 📋 Requirements

- **Windows 10/11** (primary), macOS, Linux
- **Python 3.11 or newer**
- **FFmpeg** on PATH
- **Ollama** running locally
- ~4 GB RAM minimum; 8 GB+ recommended for large-v3 Whisper model

---

## 🚀 Quick Start (Windows)

### Step 1 — Install Python 3.11+

Download from [python.org](https://www.python.org/downloads/) and make sure to check **"Add Python to PATH"** during installation.

Verify:
```
python --version
```

---

### Step 2 — Install FFmpeg

**Option A — winget (recommended):**
```
winget install --id Gyan.FFmpeg -e
```

**Option B — Chocolatey:**
```
choco install ffmpeg
```

**Option C — Manual:**
1. Download from https://ffmpeg.org/download.html (Windows builds)
2. Extract and add the `bin/` folder to your system PATH

Verify:
```
ffmpeg -version
```

---

### Step 3 — Install Ollama

1. Download from **https://ollama.com/download**
2. Run the installer
3. Open a terminal and pull the required models:

```bash
# Chat model (used for summaries and Ask AI)
ollama pull gpt-oss:20b

# Embedding model (used for semantic search / RAG)
ollama pull nomic-embed-text
```

4. Ollama starts automatically in the background. You can verify it's running:
```
ollama list
```

> **Alternative:** If you have a `llama.cpp` server, set `LECTURE_LLM__BACKEND=llamacpp` in your `.env` file and point `LECTURE_LLM__LLAMACPP__BASE_URL` to your server.

---

### Step 4 — Install Lecture LLM

**Option A — Run the pre-built EXE** *(see [Releases](https://github.com/NAIF0x0/LectureLLM/releases))*

Download `LectureLLM-Setup.zip` from the latest release, extract, and run `LectureLLM.exe`. Skip to Step 5.

**Option B — Install from source:**

```bash
git clone https://github.com/NAIF0x0/LectureLLM.git
cd LectureLLM

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

# Install dependencies
pip install -e .
```

Or using the one-click script:
```
scripts\install.bat
```

---

### Step 5 — Configure (optional)

```bash
copy .env.example .env
```

Open `.env` in any text editor. Key settings:

```env
# LLM backend: "ollama" (default) or "llamacpp"
LECTURE_LLM__BACKEND=ollama

# Whisper model size: tiny | base | small | medium | large-v3
# large-v3 is the most accurate but slowest on CPU
LECTURE_LLM__WHISPER__MODEL_SIZE=large-v3

# Force a specific language (optional — leave blank for auto-detect)
# LECTURE_LLM__WHISPER__LANGUAGE=ar

# Override audio device (leave blank to capture default output)
# LECTURE_LLM__AUDIO__INPUT_DEVICE=Headphones (My Device) [Loopback]

# Ollama settings
LECTURE_LLM__OLLAMA__CHAT_MODEL=gpt-oss:20b
LECTURE_LLM__OLLAMA__EMBEDDING_MODEL=nomic-embed-text
```

---

### Step 6 — Run

```bash
# Launch full app (GUI + API)
lecture-llm

# Or use the launcher script
scripts\run.bat
```

On first run, Lecture LLM will:
1. Create the `data/` directory structure
2. Download the Whisper `large-v3` model (~3 GB) from HuggingFace — **this only happens once**
3. Open the main window

---

## 🎯 How to Use

### Recording a Lecture

1. Click **"+ New Lecture"** → enter a title and optional subject
2. Select your audio device from the **Audio** dropdown (or leave as "Default Output Device" to capture speakers/headphones)
3. Click **"▶ Start"** to begin recording
4. The red pulsing dot and timer show that recording is active
5. Transcribed text appears in the **Transcript** tab in real-time
6. Click **"■ Stop"** when the lecture ends

> **Tip:** Lecture LLM captures **system audio** (what's playing through your speakers or headphones), not your microphone. This is perfect for recording online lectures, YouTube videos, or any audio playing on your PC.

### Asking Questions (Ask AI)

1. Select a lecture from the left panel
2. Go to the **Ask AI** tab
3. Type your question and press Enter or click **Ask**

The AI will:
- Search your lecture transcripts for relevant content (shown in **teal**: "AI — from your lectures")
- If nothing relevant is found, answer from its general knowledge (shown in **orange**: "AI — general knowledge")

### Generating a Summary

1. Select a lecture
2. Click **"Summarize"** in the toolbar
3. The summary appears in the **Summary** tab

> Currently generates a **Detailed** summary. More types (Brief, Bullet Points, Study Guide) are supported via API.

### Exporting a Transcript

In the **Transcript** tab, click **"Export"** to save the full transcript as a `.txt` file.

---

## 🏗️ Building the EXE (Windows)

```bash
# Install build dependencies
pip install pyinstaller

# Build
scripts\build_exe.bat
```

The EXE will be created at `dist\LectureLLM\LectureLLM.exe`.

> **Note:** The EXE bundles Python and all dependencies (~400 MB). The Whisper model (~3 GB) and Ollama are still required separately.

---

## 🗂️ Project Structure

```
LectureLLM/
├── lecture_llm/
│   ├── core/               # Domain models, interfaces, events, exceptions
│   ├── application/        # Use cases: pipeline, RAG, summary, lecture service
│   ├── infrastructure/     # Audio capture, Whisper, Ollama, llama.cpp, SQLite
│   ├── api/                # FastAPI internal server (localhost:8765)
│   ├── ui/                 # PySide6 GUI
│   └── config/             # All settings via pydantic-settings
├── scripts/
│   ├── install.bat         # One-click installer (Windows)
│   ├── run.bat             # Launcher
│   └── build_exe.bat       # PyInstaller build script
├── tests/
├── .env.example            # Configuration template
└── pyproject.toml
```

---

## ⚙️ Architecture

```
┌─────────────────────────────────────────────────────┐
│                    PySide6 GUI                       │
│  Lecture List │ Transcript │ Summary │ Ask AI        │
└───────────────────────┬─────────────────────────────┘
                        │ HTTP (localhost:8765)
┌───────────────────────▼─────────────────────────────┐
│                  FastAPI Internal API                 │
└───────────────────────┬─────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────┐
│              Application Layer (use cases)            │
│  RecordingPipeline │ RAGService │ SummaryService     │
└──────┬────────────────────────────┬──────────────────┘
       │                            │
┌──────▼──────┐            ┌───────▼───────────────────┐
│ faster-     │            │  Ollama / llama.cpp        │
│ whisper     │            │  Chat + Embeddings         │
└──────┬──────┘            └───────────────────────────┘
       │
┌──────▼──────────────────────────────────────────────┐
│              SQLite (WAL mode) via SQLAlchemy         │
│  Lectures │ TranscriptChunks │ Embeddings │ Summaries │
└─────────────────────────────────────────────────────┘
```

**Real-time pipeline:**
```
WASAPI Loopback (20s chunks)
        │
        ▼
faster-whisper (thread pool) → TranscriptChunk → SQLite
        │
        ▼
Ollama /api/embed → Embedding → SQLite → RAG ready
```

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---|---|
| **No audio devices listed** | Click ↺ to refresh. Make sure audio is playing before recording. |
| **Transcription produces empty text** | Audio too quiet. Try speaking closer or increasing system volume. |
| **Whisper model downloading slowly** | First-run only (~3 GB). Wait for it to complete. |
| **"Ollama model not found"** | Run `ollama pull gpt-oss:20b` and `ollama pull nomic-embed-text` |
| **Summary failed** | Ensure Ollama is running: open a terminal and run `ollama serve` |
| **Arabic text appears LTR** | The transcript panel auto-detects RTL — ensure Whisper detected Arabic (check logs) |
| **App won't start** | Check that Python 3.11+ is installed and `.venv` is activated |

---

## 🔧 Configuration Reference

All settings can be set in `.env` using the prefix `LECTURE_LLM__`:

| Setting | Default | Description |
|---|---|---|
| `LECTURE_LLM__BACKEND` | `ollama` | LLM backend: `ollama` or `llamacpp` |
| `LECTURE_LLM__WHISPER__MODEL_SIZE` | `large-v3` | Whisper model size |
| `LECTURE_LLM__WHISPER__LANGUAGE` | `auto` | Transcription language (BCP-47 or `auto`) |
| `LECTURE_LLM__AUDIO__CHUNK_SECONDS` | `20` | Audio chunk duration in seconds |
| `LECTURE_LLM__AUDIO__INPUT_DEVICE` | `` | Audio device name (empty = default output) |
| `LECTURE_LLM__OLLAMA__BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `LECTURE_LLM__OLLAMA__CHAT_MODEL` | `gpt-oss:20b` | Chat model name |
| `LECTURE_LLM__OLLAMA__EMBEDDING_MODEL` | `nomic-embed-text` | Embedding model name |
| `LECTURE_LLM__LLAMACPP__BASE_URL` | `http://localhost:8080` | llama.cpp server URL |
| `LECTURE_LLM__APP__API_PORT` | `8765` | Internal API port |

---

## 📜 License

MIT — free for personal and commercial use.
