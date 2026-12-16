import { InferenceSettings } from '../types';

/**
 * Generates deterministic, realistic offline coding assistant responses in the web preview
 * so users can test Markdown rendering, Copy Code, Stop Generating, and parameter tuning
 * with zero external cloud calls.
 */
export function buildLocalPreviewResponse(
  prompt: string,
  modelName: string,
  settings: InferenceSettings
): string {
  const lower = prompt.toLowerCase();

  if (lower.includes('range') || lower.includes('download') || lower.includes('resume')) {
    return `Here is a resumable HTTP \`Range\` downloader pattern using \`.part\` staging files, matching \`hf_downloader.py\` (running locally with **${modelName}** at \`temperature=${settings.temperature.toFixed(2)}\`, \`max_length=${settings.maxLength}\`):

\`\`\`python
from pathlib import Path
import requests

def download_with_resume(url: str, dest_path: Path, chunk_size: int = 262144) -> None:
    part_path = dest_path.with_name(dest_path.name + ".part")
    existing_bytes = part_path.stat().st_size if part_path.is_file() else 0
    headers = {"Range": f"bytes={existing_bytes}-"} if existing_bytes > 0 else {}

    with requests.get(url, headers=headers, stream=True, timeout=30) as resp:
        mode = "ab" if resp.status_code == 206 else "wb"
        resp.raise_for_status()
        with open(part_path, mode) as fh:
            for chunk in resp.iter_content(chunk_size=chunk_size):
                if chunk:
                    fh.write(chunk)

    part_path.replace(dest_path)
\`\`\`

Once every chunk finishes writing, \`part_path.replace(dest_path)\` atomically promotes the completed file on Windows.`;
  }

  if (lower.includes('sqlite') || lower.includes('db') || lower.includes('schema')) {
    return `Here is a thread-safe SQLite repository helper for Windows desktop apps using \`PRAGMA foreign_keys = ON\` (**${modelName}** · \`top_p=${settings.topP.toFixed(2)}\`):

\`\`\`python
import sqlite3
import threading
from pathlib import Path

class LocalStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        with self._lock, self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS snippets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    code TEXT NOT NULL
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn
\`\`\`

Using a \`threading.Lock()\` guarantees safe concurrent reads and writes between background workers and the UI thread.`;
  }

  return `Generated locally by **${modelName}** (\`max_length=${settings.maxLength}\` · \`temperature=${settings.temperature.toFixed(2)}\` · \`top_p=${settings.topP.toFixed(2)}\`):

Here is a clean Python implementation tailored to your request:

\`\`\`python
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable

@dataclass(frozen=True)
class TaskResult:
    name: str
    elapsed_ms: float
    ok: bool

def summarize_tasks(results: Iterable[TaskResult]) -> dict[str, float]:
    items = list(results)
    if not items:
        return {"count": 0.0, "avg_ms": 0.0, "pass_rate": 0.0}

    passed = sum(1 for item in items if item.ok)
    total_ms = sum(item.elapsed_ms for item in items)
    return {
        "count": float(len(items)),
        "avg_ms": round(total_ms / len(items), 2),
        "pass_rate": round((passed / len(items)) * 100.0, 1),
    }
\`\`\`

In the Windows desktop app (\`onnx_llm_engine.py\`), tokens from your local ONNX model stream directly via \`onnxruntime_genai.Generator\` inside a daemon worker thread with zero network requests.`;
}
