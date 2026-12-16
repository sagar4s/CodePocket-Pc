To run the desktop app on Windows:
Extract or open the offline_coder folder, create and activate a virtual environment (python -m venv .venv then .\.venv\Scripts\Activate.ps1), and install dependencies with pip install -r requirements.txt (optionally swapping onnxruntime-genai for onnxruntime-genai-cuda or onnxruntime-genai-directml for GPU acceleration).
Launch the app with python app.py, download an INT4 ONNX model in Model Manager into %LOCALAPPDATA%\OfflineCoder\models\, load it from the top bar, and chat 100% offline.
