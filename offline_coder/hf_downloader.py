"""In-app Hugging Face ONNX GenAI model downloader with .part + HTTP Range resume."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

import requests

from db import get_app_data_dir

HF_API_BASE = "https://huggingface.co/api/models"
HF_RESOLVE_BASE = "https://huggingface.co"
CHUNK_SIZE = 1024 * 256  # 256 KB streaming chunks


@dataclass(frozen=True)
class PresetModel:
    model_name: str
    display_name: str
    repo_id: str
    revision: str
    subfolder: str
    quantization: str
    approx_size: str
    description: str


PRESET_MODELS: list[PresetModel] = [
    PresetModel(
        model_name="phi-4-mini-instruct-onnx-int4",
        display_name="Phi-4-mini-instruct (ONNX int4 CPU)",
        repo_id="microsoft/Phi-4-mini-instruct-onnx",
        revision="main",
        subfolder="cpu_and_mobile/cpu-int4-rtn-block-32-acc-level-4",
        quantization="INT4 RTN Block-32",
        approx_size="~2.5 GB",
        description="Official Microsoft Phi-4-mini quantized for fast CPU coding & reasoning.",
    ),
    PresetModel(
        model_name="qwen2.5-coder-3b-instruct-onnx-int4",
        display_name="Qwen2.5-Coder-3B-Instruct (ONNX int4)",
        repo_id="9thLevelSoftware/qwen2.5-coder-3b-instruct-onnx-genai-int4",
        revision="main",
        subfolder="",
        quantization="INT4 GenAI",
        approx_size="~2.1 GB",
        description="Dedicated code-generation & refactoring model tuned for multi-language coding.",
    ),
    PresetModel(
        model_name="deepseek-r1-distill-qwen-7b-onnx-int4",
        display_name="DeepSeek-R1-Distill-Qwen-7B (ONNX int4)",
        repo_id="keisuke-miyako/DeepSeek-R1-Distill-Qwen-7B-onnx-int4",
        revision="main",
        subfolder="",
        quantization="INT4 GenAI",
        approx_size="~4.6 GB",
        description="Step-by-step reasoning and complex algorithm synthesis (16 GB+ RAM recommended).",
    ),
    PresetModel(
        model_name="qwen2.5-1.5b-instruct-onnx-int4",
        display_name="Qwen2.5-1.5B-Instruct (ONNX int4)",
        repo_id="keisuke-miyako/Qwen2.5-1.5B-Instruct-onnx-int4",
        revision="main",
        subfolder="",
        quantization="INT4 GenAI",
        approx_size="~1.2 GB",
        description="Ultra-lightweight model for rapid local snippets on laptops with 8 GB RAM.",
    ),
]


@dataclass
class RemoteFile:
    repo_path: str
    relative_path: str
    size: int
    download_url: str


@dataclass
class LocalModelInfo:
    model_name: str
    path: Path
    size_mb: float
    ready: bool
    has_partial_files: bool
    repo_id: str = ""
    revision: str = "main"
    subfolder: str = ""


@dataclass
class DownloadProgress:
    model_name: str
    status: str  # fetching | downloading | paused | completed | cancelled | error
    percent: float
    downloaded_bytes: int
    total_bytes: int
    current_file: str
    files_done: int
    files_total: int
    speed_mbps: float = 0.0
    error_message: str = ""


def get_models_root() -> Path:
    root = get_app_data_dir() / "models"
    root.mkdir(parents=True, exist_ok=True)
    return root


def sanitize_model_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip()).strip("-.")
    return cleaned or "custom-onnx-model"


def _encode_path_segments(path_str: str) -> str:
    parts = [p for p in path_str.strip("/").split("/") if p]
    return "/".join(quote(p, safe="") for p in parts)


def fetch_hf_tree(
    repo_id: str,
    revision: str = "main",
    subfolder: str = "",
    timeout: int = 20,
) -> list[RemoteFile]:
    """Recursively list downloadable files from the Hugging Face model tree API."""
    repo_id = repo_id.strip().strip("/")
    revision = revision.strip() or "main"
    root_sub = subfolder.strip().strip("/")

    if not repo_id or "/" not in repo_id:
        raise ValueError("Repository ID must be in 'owner/repo-name' format.")

    files: list[RemoteFile] = []
    queue_dirs: list[str] = [root_sub]
    session = requests.Session()
    session.headers.update({"User-Agent": "OfflineCoder-Desktop/1.0"})

    while queue_dirs:
        current_dir = queue_dirs.pop(0)
        encoded_rev = quote(revision, safe="")
        if current_dir:
            encoded_dir = _encode_path_segments(current_dir)
            url = f"{HF_API_BASE}/{repo_id}/tree/{encoded_rev}/{encoded_dir}"
        else:
            url = f"{HF_API_BASE}/{repo_id}/tree/{encoded_rev}"

        resp = session.get(url, timeout=timeout)
        if resp.status_code == 404:
            raise FileNotFoundError(
                f"Hugging Face path not found: {repo_id} (rev={revision}, subfolder={current_dir or '/'})"
            )
        resp.raise_for_status()
        entries = resp.json()

        for entry in entries:
            entry_type = entry.get("type")
            entry_path = entry.get("path", "")
            if entry_type == "directory":
                queue_dirs.append(entry_path)
            elif entry_type == "file":
                # Skip repository documentation clutter that isn't needed for inference
                if entry_path.lower().endswith((".md", ".gitattributes")):
                    continue
                size = int(
                    (entry.get("lfs") or {}).get("size")
                    or entry.get("size")
                    or 0
                )
                if root_sub and entry_path.startswith(root_sub + "/"):
                    rel_path = entry_path[len(root_sub) + 1 :]
                else:
                    rel_path = entry_path
                encoded_file_path = _encode_path_segments(entry_path)
                download_url = (
                    f"{HF_RESOLVE_BASE}/{repo_id}/resolve/{encoded_rev}/{encoded_file_path}"
                )
                files.append(
                    RemoteFile(
                        repo_path=entry_path,
                        relative_path=rel_path,
                        size=size,
                        download_url=download_url,
                    )
                )

    if not files:
        raise RuntimeError("No downloadable model files were found at that Hugging Face path.")

    has_genai_config = any(f.relative_path.endswith("genai_config.json") for f in files)
    if not has_genai_config:
        raise RuntimeError(
            "Selected path does not contain 'genai_config.json'. "
            "Make sure you point to an onnxruntime-genai compatible subfolder."
        )

    return sorted(files, key=lambda f: f.relative_path)


def list_local_models() -> list[LocalModelInfo]:
    """Scan %LOCALAPPDATA%/OfflineCoder/models/ for ready and partial downloads."""
    root = get_models_root()
    models: list[LocalModelInfo] = []

    for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
            continue

        total_bytes = 0
        has_part = False
        for file_path in entry.rglob("*"):
            if file_path.is_file():
                total_bytes += file_path.stat().st_size
                if file_path.name.endswith(".part"):
                    has_part = True

        has_config = (entry / "genai_config.json").is_file()
        meta_file = entry / ".download_meta.json"
        repo_id = ""
        revision = "main"
        subfolder = ""
        if meta_file.is_file():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                repo_id = meta.get("repo_id", "")
                revision = meta.get("revision", "main")
                subfolder = meta.get("subfolder", "")
            except Exception:
                pass

        models.append(
            LocalModelInfo(
                model_name=entry.name,
                path=entry,
                size_mb=round(total_bytes / (1024 * 1024), 1),
                ready=has_config and not has_part,
                has_partial_files=has_part,
                repo_id=repo_id,
                revision=revision,
                subfolder=subfolder,
            )
        )
    return models


def delete_local_model(model_name: str) -> None:
    target = get_models_root() / sanitize_model_name(model_name)
    if target.exists() and target.is_dir():
        shutil.rmtree(target)


@dataclass
class DownloadJob:
    model_name: str
    repo_id: str
    revision: str
    subfolder: str
    pause_event: threading.Event = field(default_factory=threading.Event)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    thread: Optional[threading.Thread] = None
    last_progress: Optional[DownloadProgress] = None


class HFModelDownloader:
    """Manages resumable multi-file model downloads with Pause, Resume, Cancel, Delete."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active_job: Optional[DownloadJob] = None

    @property
    def is_busy(self) -> bool:
        with self._lock:
            return (
                self._active_job is not None
                and self._active_job.thread is not None
                and self._active_job.thread.is_alive()
            )

    def start_download(
        self,
        model_name: str,
        repo_id: str,
        revision: str = "main",
        subfolder: str = "",
        on_progress: Optional[Callable[[DownloadProgress], None]] = None,
    ) -> DownloadJob:
        if self.is_busy:
            raise RuntimeError("A model download is already active. Pause or cancel it first.")

        clean_name = sanitize_model_name(model_name)
        job = DownloadJob(
            model_name=clean_name,
            repo_id=repo_id.strip(),
            revision=revision.strip() or "main",
            subfolder=subfolder.strip().strip("/"),
        )

        with self._lock:
            self._active_job = job

        worker = threading.Thread(
            target=self._run_download,
            args=(job, on_progress),
            daemon=True,
        )
        job.thread = worker
        worker.start()
        return job

    def pause(self) -> None:
        with self._lock:
            if self._active_job:
                self._active_job.pause_event.set()

    def resume(self) -> None:
        with self._lock:
            if self._active_job:
                self._active_job.pause_event.clear()

    def cancel(self) -> None:
        with self._lock:
            if self._active_job:
                self._active_job.cancel_event.set()
                self._active_job.pause_event.clear()

    def _emit(
        self,
        job: DownloadJob,
        on_progress: Optional[Callable[[DownloadProgress], None]],
        progress: DownloadProgress,
    ) -> None:
        job.last_progress = progress
        if on_progress:
            on_progress(progress)

    def _run_download(
        self,
        job: DownloadJob,
        on_progress: Optional[Callable[[DownloadProgress], None]],
    ) -> None:
        dest_dir = get_models_root() / job.model_name
        dest_dir.mkdir(parents=True, exist_ok=True)

        # Save source metadata so incomplete downloads can be resumed across app restarts
        meta_path = dest_dir / ".download_meta.json"
        meta_path.write_text(
            json.dumps(
                {
                    "repo_id": job.repo_id,
                    "revision": job.revision,
                    "subfolder": job.subfolder,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        try:
            self._emit(
                job,
                on_progress,
                DownloadProgress(
                    model_name=job.model_name,
                    status="fetching",
                    percent=0.0,
                    downloaded_bytes=0,
                    total_bytes=0,
                    current_file="Fetching Hugging Face file tree...",
                    files_done=0,
                    files_total=0,
                ),
            )

            files = fetch_hf_tree(job.repo_id, job.revision, job.subfolder)
            total_bytes = sum(f.size for f in files)
            files_total = len(files)

            # Calculate already completed or partial bytes on disk for accurate resume progress
            completed_bytes = 0
            files_done = 0
            for rf in files:
                final_path = dest_dir / rf.relative_path
                part_path = final_path.with_name(final_path.name + ".part")
                if final_path.is_file() and (rf.size == 0 or final_path.stat().st_size == rf.size):
                    completed_bytes += final_path.stat().st_size
                    files_done += 1
                elif part_path.is_file():
                    completed_bytes += part_path.stat().st_size

            session = requests.Session()
            session.headers.update({"User-Agent": "OfflineCoder-Desktop/1.0"})

            for rf in files:
                if job.cancel_event.is_set():
                    self._cleanup_partials(dest_dir)
                    self._emit(
                        job,
                        on_progress,
                        DownloadProgress(
                            model_name=job.model_name,
                            status="cancelled",
                            percent=0.0,
                            downloaded_bytes=0,
                            total_bytes=total_bytes,
                            current_file="Cancelled",
                            files_done=files_done,
                            files_total=files_total,
                        ),
                    )
                    return

                final_path = dest_dir / rf.relative_path
                final_path.parent.mkdir(parents=True, exist_ok=True)
                part_path = final_path.with_name(final_path.name + ".part")

                if final_path.is_file() and (rf.size == 0 or final_path.stat().st_size == rf.size):
                    continue

                existing_size = part_path.stat().st_size if part_path.is_file() else 0
                if rf.size > 0 and existing_size >= rf.size:
                    part_path.replace(final_path)
                    files_done += 1
                    continue

                headers = {}
                mode = "wb"
                if existing_size > 0:
                    headers["Range"] = f"bytes={existing_size}-"
                    mode = "ab"

                resp = session.get(
                    rf.download_url,
                    headers=headers,
                    stream=True,
                    timeout=30,
                    allow_redirects=True,
                )

                # If server returns 200 instead of 206, restart this file cleanly
                if resp.status_code == 200 and existing_size > 0:
                    completed_bytes = max(0, completed_bytes - existing_size)
                    existing_size = 0
                    mode = "wb"
                elif resp.status_code == 416 and part_path.is_file():
                    part_path.replace(final_path)
                    files_done += 1
                    continue

                resp.raise_for_status()

                if total_bytes == 0 and resp.headers.get("Content-Length"):
                    rf.size = int(resp.headers["Content-Length"]) + existing_size

                speed_window_bytes = 0
                speed_window_start = time.monotonic()
                speed_mbps = 0.0
                last_ui_emit = 0.0

                with open(part_path, mode) as fh:
                    for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                        while job.pause_event.is_set():
                            pct = (completed_bytes / total_bytes * 100.0) if total_bytes else 0.0
                            self._emit(
                                job,
                                on_progress,
                                DownloadProgress(
                                    model_name=job.model_name,
                                    status="paused",
                                    percent=min(pct, 100.0),
                                    downloaded_bytes=completed_bytes,
                                    total_bytes=total_bytes,
                                    current_file=rf.relative_path,
                                    files_done=files_done,
                                    files_total=files_total,
                                    speed_mbps=0.0,
                                ),
                            )
                            if job.cancel_event.is_set():
                                break
                            time.sleep(0.2)

                        if job.cancel_event.is_set():
                            resp.close()
                            break

                        if not chunk:
                            continue

                        fh.write(chunk)
                        chunk_len = len(chunk)
                        completed_bytes += chunk_len
                        speed_window_bytes += chunk_len

                        now = time.monotonic()
                        elapsed = now - speed_window_start
                        if elapsed >= 0.5:
                            speed_mbps = (speed_window_bytes / (1024 * 1024)) / elapsed
                            speed_window_bytes = 0
                            speed_window_start = now

                        if now - last_ui_emit >= 0.12:
                            pct = (completed_bytes / total_bytes * 100.0) if total_bytes else 0.0
                            self._emit(
                                job,
                                on_progress,
                                DownloadProgress(
                                    model_name=job.model_name,
                                    status="downloading",
                                    percent=min(pct, 100.0),
                                    downloaded_bytes=completed_bytes,
                                    total_bytes=total_bytes,
                                    current_file=rf.relative_path,
                                    files_done=files_done,
                                    files_total=files_total,
                                    speed_mbps=speed_mbps,
                                ),
                            )
                            last_ui_emit = now

                if job.cancel_event.is_set():
                    self._cleanup_partials(dest_dir)
                    self._emit(
                        job,
                        on_progress,
                        DownloadProgress(
                            model_name=job.model_name,
                            status="cancelled",
                            percent=0.0,
                            downloaded_bytes=0,
                            total_bytes=total_bytes,
                            current_file="Cancelled",
                            files_done=files_done,
                            files_total=files_total,
                        ),
                    )
                    return

                part_path.replace(final_path)
                files_done += 1

            self._emit(
                job,
                on_progress,
                DownloadProgress(
                    model_name=job.model_name,
                    status="completed",
                    percent=100.0,
                    downloaded_bytes=total_bytes or completed_bytes,
                    total_bytes=total_bytes or completed_bytes,
                    current_file="All files verified",
                    files_done=files_total,
                    files_total=files_total,
                    speed_mbps=0.0,
                ),
            )
        except Exception as exc:
            self._emit(
                job,
                on_progress,
                DownloadProgress(
                    model_name=job.model_name,
                    status="error",
                    percent=0.0,
                    downloaded_bytes=0,
                    total_bytes=0,
                    current_file="",
                    files_done=0,
                    files_total=0,
                    error_message=str(exc),
                ),
            )

    @staticmethod
    def _cleanup_partials(dest_dir: Path) -> None:
        for p in dest_dir.rglob("*.part"):
            try:
                p.unlink()
            except OSError:
                pass
