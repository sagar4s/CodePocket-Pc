# OfflineCoder — Windows Offline AI Coding Assistant

A clean Windows desktop ChatGPT-style offline AI coding assistant built with **CustomTkinter**, **SQLite**, and **ONNX Runtime GenAI** (`onnxruntime-genai`), featuring an in-app resumable Hugging Face ONNX model downloader.

## Project Structure

- `app.py` — Main CustomTkinter UI (sidebar chat history, Markdown + Copy Code blocks, inference sliders, Model Manager)
- `hf_downloader.py` — Hugging Face `tree` API fetcher and `.part` + HTTP `Range` resumable downloader (`Pause`, `Resume`, `Cancel`, `Delete`)
- `onnx_llm_engine.py` — 100% offline `onnxruntime_genai` model loader, token streamer, stop signal, and RAM unloader
- `db.py` — Thread-safe SQLite database for chats, messages, and settings (`%LOCALAPPDATA%\OfflineCoder\chats.db`)
- `requirements.txt` — Python dependencies

## Windows Setup & Run Instructions

1. **Install Python 3.10 – 3.12 (64-bit)** on Windows from [python.org](https://www.python.org/downloads/windows/).
2. **Create and activate a virtual environment** inside the `offline_coder` folder:

```powershell
cd offline_coder
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. **Install dependencies**:

```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

> **Optional GPU Acceleration on Windows:**
> - NVIDIA CUDA: `pip uninstall -y onnxruntime-genai && pip install onnxruntime-genai-cuda`
> - DirectML (AMD / Intel / NVIDIA DX12): `pip uninstall -y onnxruntime-genai && pip install onnxruntime-genai-directml`

4. **Launch OfflineCoder**:

```powershell
python app.py
```

## Storage Locations on Windows

- **Downloaded ONNX Models:** `%LOCALAPPDATA%\OfflineCoder\models\<model_name>\`
- **SQLite Chat History & Settings:** `%LOCALAPPDATA%\OfflineCoder\chats.db`

Once a model finishes downloading, you can disconnect from the internet completely and run 100% offline local inference.
