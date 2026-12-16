OfflineCoder
Gemini
Build a complete, clean Windows desktop ChatGPT-style offline AI coding assistant in Python (using CustomTkinter or PySide6) with an In-App Hugging Face ONNX Model Downloader and local storage model loader.
Core Requirements:
In-App Model Downloader (Hugging Face Direct Download):
Include a "Model Manager / Downloader" view with preset int4 ONNX GenAI coding models (e.g., Qwen2.5-Coder, Phi-4-mini, DeepSeek-Coder) plus custom Hugging Face repo_id and subfolder inputs.
Fetch file lists from https://huggingface.co/api/models/{repo_id}/tree/{revision}/{subfolder} and download files into %LOCALAPPDATA%/OfflineCoder/models/<model_name>/ using .part files and HTTP Range headers for Pause, Resume, Cancel, and Delete.
Show overall progress percentage, MB downloaded / total MB, and current file name.
100% Offline Local Inference (onnxruntime-genai):
Load downloaded ONNX GenAI folders from local disk using onnxruntime_genai with zero cloud API calls.
Stream generated tokens live to the chat UI in a background worker thread so the UI stays responsive, with a "Stop Generating" button and an "Unload Model" button to free RAM.
ChatGPT-Style UI:
Sidebar with chat history saved locally in SQLite, "New Chat" button, and "Model Manager".
Main chat area with Markdown/code blocks, "Copy Code" button, and inference settings (max_length, temperature, top_p).
Deliverables:
Provide requirements.txt, modular Python files (hf_downloader.py, onnx_llm_engine.py, db.py, app.py), and clear run instructions for Windows.
Gemini 4 Hydrogen
Ran for 4m 1s

Worked for 4m 1s

Thought for 3m 31s

Read 3 files

Edited 18 files
Create Windows Python desktop modules
Done
Configure web studio fonts and styling
Done
Build interactive Chat and Model Manager UI
Done
Wire Python project export and verification
Done
I built the OfflineCoder Windows Python desktop application (offline_coder/app.py, hf_downloader.py, onnx_llm_engine.py, db.py, requirements.txt, and README.md) along with an interactive web companion where you can test the ChatGPT-style UI, inspect live Hugging Face ONNX repository file trees, and download the complete Windows project as a .zip archive from the Python Desktop Code tab.
To run the desktop app on Windows:
Extract or open the offline_coder folder, create and activate a virtual environment (python -m venv .venv then .\.venv\Scripts\Activate.ps1), and install dependencies with pip install -r requirements.txt (optionally swapping onnxruntime-genai for onnxruntime-genai-cuda or onnxruntime-genai-directml for GPU acceleration).
Launch the app with python app.py, download an INT4 ONNX model in Model Manager into %LOCALAPPDATA%\OfflineCoder\models\, load it from the top bar, and chat 100% offline.
