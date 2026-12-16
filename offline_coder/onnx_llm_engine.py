"""100% offline local inference engine powered by onnxruntime-genai."""

from __future__ import annotations

import gc
import json
import threading
from pathlib import Path
from typing import Callable, Optional

try:
    import onnxruntime_genai as og
except ImportError:  # Allows UI inspection even before onnxruntime-genai is installed
    og = None  # type: ignore[assignment]


DEFAULT_SYSTEM_PROMPT = (
    "You are an expert offline software engineering assistant. "
    "Write clean, accurate, well-structured code inside Markdown fenced code blocks "
    "with language tags, and keep explanations concise."
)


class OnnxLLMEngine:
    """Thread-safe local ONNX Runtime GenAI model loader and token streamer."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._tokenizer = None
        self._loaded_model_name: str = ""
        self._loaded_model_path: Optional[Path] = None
        self._model_type: str = ""

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._model is not None and self._tokenizer is not None

    @property
    def loaded_model_name(self) -> str:
        with self._lock:
            return self._loaded_model_name

    def load_model(self, model_dir: Path, model_name: str = "") -> None:
        """Load an ONNX GenAI model folder from local disk with zero network calls."""
        if og is None:
            raise RuntimeError(
                "onnxruntime-genai is not installed. Run: pip install -r requirements.txt"
            )

        config_path = model_dir / "genai_config.json"
        if not config_path.is_file():
            raise FileNotFoundError(
                f"Missing 'genai_config.json' in {model_dir}. Model may be incomplete."
            )

        model_type = ""
        try:
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            model_type = str(cfg.get("model", {}).get("type", "")).lower()
        except Exception:
            pass

        self.unload_model()

        with self._lock:
            model = og.Model(str(model_dir))
            tokenizer = og.Tokenizer(model)
            self._model = model
            self._tokenizer = tokenizer
            self._loaded_model_name = model_name or model_dir.name
            self._loaded_model_path = model_dir
            self._model_type = model_type

    def unload_model(self) -> None:
        """Release model and tokenizer from memory and trigger garbage collection."""
        with self._lock:
            self._tokenizer = None
            self._model = None
            self._loaded_model_name = ""
            self._loaded_model_path = None
            self._model_type = ""
        gc.collect()

    def _build_prompt(self, messages: list[dict[str, str]], system_prompt: str) -> str:
        full_messages = [{"role": "system", "content": system_prompt}] + messages

        # Prefer the model's native Jinja chat template when supported by onnxruntime-genai
        if self._tokenizer is not None and hasattr(self._tokenizer, "apply_chat_template"):
            try:
                formatted = self._tokenizer.apply_chat_template(
                    json.dumps(full_messages),
                    add_generation_prompt=True,
                )
                if isinstance(formatted, str) and formatted.strip():
                    return formatted
            except Exception:
                pass

        hint = f"{self._model_type} {self._loaded_model_name}".lower()

        # Phi-3 / Phi-4 instruction template
        if "phi" in hint:
            parts = []
            for m in full_messages:
                parts.append(f"<|{m['role']}|>\n{m['content']}<|end|>\n")
            parts.append("<|assistant|>\n")
            return "".join(parts)

        # DeepSeek-R1 / DeepSeek-Coder template
        if "deepseek" in hint:
            parts = [f"<｜begin▁of▁sentence｜>{system_prompt}\n"]
            for m in messages:
                if m["role"] == "user":
                    parts.append(f"<｜User｜>{m['content']}")
                elif m["role"] == "assistant":
                    parts.append(f"<｜Assistant｜>{m['content']}<｜end▁of▁sentence｜>")
            parts.append("<｜Assistant｜>")
            return "".join(parts)

        # Qwen2.5 / ChatML default template
        parts = []
        for m in full_messages:
            parts.append(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n")
        parts.append("<|im_start|>assistant\n")
        return "".join(parts)

    def generate_stream_async(
        self,
        messages: list[dict[str, str]],
        max_length: int = 2048,
        temperature: float = 0.2,
        top_p: float = 0.95,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        stop_event: Optional[threading.Event] = None,
        on_token: Optional[Callable[[str], None]] = None,
        on_complete: Optional[Callable[[bool], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> threading.Thread:
        """Stream tokens in a background worker thread so the UI stays responsive."""
        thread = threading.Thread(
            target=self._generate_worker,
            args=(
                messages,
                max_length,
                temperature,
                top_p,
                system_prompt,
                stop_event or threading.Event(),
                on_token,
                on_complete,
                on_error,
            ),
            daemon=True,
        )
        thread.start()
        return thread

    def _generate_worker(
        self,
        messages: list[dict[str, str]],
        max_length: int,
        temperature: float,
        top_p: float,
        system_prompt: str,
        stop_event: threading.Event,
        on_token: Optional[Callable[[str], None]],
        on_complete: Optional[Callable[[bool], None]],
        on_error: Optional[Callable[[str], None]],
    ) -> None:
        generator = None
        params = None
        was_stopped = False

        try:
            with self._lock:
                model = self._model
                tokenizer = self._tokenizer

            if model is None or tokenizer is None:
                raise RuntimeError("No local model is loaded. Load a model before chatting.")

            prompt = self._build_prompt(messages, system_prompt)
            input_tokens = tokenizer.encode(prompt)
            prompt_len = len(input_tokens)

            params = og.GeneratorParams(model)
            effective_max_len = max(int(max_length), prompt_len + 128)
            search_options = {
                "max_length": effective_max_len,
                "do_sample": bool(temperature > 0.0),
                "top_p": float(top_p),
            }
            if temperature > 0.0:
                search_options["temperature"] = float(temperature)

            params.set_search_options(**search_options)

            # Support both newer (append_tokens) and older (params.input_ids) onnxruntime-genai APIs
            if hasattr(params, "input_ids"):
                params.input_ids = input_tokens
                generator = og.Generator(model, params)
            else:
                generator = og.Generator(model, params)
                generator.append_tokens(input_tokens)

            tokenizer_stream = tokenizer.create_stream()

            while not generator.is_done():
                if stop_event.is_set():
                    was_stopped = True
                    break

                if hasattr(generator, "compute_logits"):
                    generator.compute_logits()
                generator.generate_next_token()

                new_token = generator.get_next_tokens()[0]
                text_piece = tokenizer_stream.decode(new_token)
                if text_piece and on_token:
                    on_token(text_piece)

            if on_complete:
                on_complete(was_stopped)
        except Exception as exc:
            if on_error:
                on_error(str(exc))
        finally:
            if generator is not None:
                del generator
            if params is not None:
                del params
