"""OfflineCoder — Windows ChatGPT-Style Offline AI Coding Assistant."""

from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Optional

import customtkinter as ctk

from db import ChatDatabase, ChatSummary
from hf_downloader import (
    PRESET_MODELS,
    DownloadProgress,
    HFModelDownloader,
    LocalModelInfo,
    delete_local_model,
    get_models_root,
    list_local_models,
)
from onnx_llm_engine import OnnxLLMEngine

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG_APP = "#0F172A"
BG_SIDEBAR = "#111827"
BG_SURFACE = "#1E293B"
BG_CODE = "#0B1120"
BORDER_SUBTLE = "#334155"
ACCENT_BLUE = "#2563EB"
ACCENT_HOVER = "#1D4ED8"
TEXT_PRIMARY = "#F8FAFC"
TEXT_MUTED = "#94A3B8"


def parse_markdown_segments(markdown_text: str) -> list[tuple[str, str, str]]:
    """Split text into ('text', '', content) and ('code', lang, code) segments."""
    pattern = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)
    segments: list[tuple[str, str, str]] = []
    last_idx = 0

    for match in pattern.finditer(markdown_text):
        if match.start() > last_idx:
            prose = markdown_text[last_idx : match.start()].strip()
            if prose:
                segments.append(("text", "", prose))
        lang = match.group(1).strip() or "code"
        code = match.group(2).rstrip("\n")
        segments.append(("code", lang, code))
        last_idx = match.end()

    if last_idx < len(markdown_text):
        trailing = markdown_text[last_idx:].strip()
        if trailing:
            segments.append(("text", "", trailing))

    if not segments and markdown_text.strip():
        segments.append(("text", "", markdown_text.strip()))

    return segments


class OfflineCoderApp(ctk.CTk):
    """Main CustomTkinter desktop application window."""

    def __init__(self) -> None:
        super().__init__()
        self.title("OfflineCoder — Local ONNX AI Coding Assistant")
        self.geometry("1280x820")
        self.minsize(980, 640)
        self.configure(fg_color=BG_APP)

        self.db = ChatDatabase()
        self.downloader = HFModelDownloader()
        self.engine = OnnxLLMEngine()

        self.current_chat_id: Optional[str] = None
        self.active_view: str = "chat"  # "chat" | "models"
        self.settings_visible: bool = False

        # Background thread communication queues
        self.token_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.download_queue: queue.Queue[DownloadProgress] = queue.Queue()
        self.stop_event: Optional[threading.Event] = None
        self.is_generating: bool = False
        self.streaming_text_buffer: str = ""
        self.streaming_box: Optional[ctk.CTkTextbox] = None

        self.local_models: list[LocalModelInfo] = []
        self._load_settings_vars()
        self._build_layout()
        self._refresh_local_models()
        self._refresh_chat_list()

        # Start with a clean chat or the most recent chat
        chats = self.db.list_chats()
        if chats:
            self._open_chat(chats[0].id)
        else:
            self._new_chat()

        self.after(40, self._poll_queues)

    def _load_settings_vars(self) -> None:
        saved = self.db.get_settings()
        self.max_length_var = tk.IntVar(value=int(saved.get("max_length", "2048")))
        self.temperature_var = tk.DoubleVar(value=float(saved.get("temperature", "0.2")))
        self.top_p_var = tk.DoubleVar(value=float(saved.get("top_p", "0.95")))

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---- LEFT SIDEBAR ----
        self.sidebar = ctk.CTkFrame(
            self,
            width=260,
            corner_radius=0,
            fg_color=BG_SIDEBAR,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(3, weight=1)
        self.sidebar.grid_columnconfigure(0, weight=1)

        brand_label = ctk.CTkLabel(
            self.sidebar,
            text="OfflineCoder",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        brand_label.grid(row=0, column=0, padx=16, pady=(18, 12), sticky="ew")

        nav_actions = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_actions.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")
        nav_actions.grid_columnconfigure(0, weight=1)

        self.new_chat_btn = ctk.CTkButton(
            nav_actions,
            text="+ New Chat",
            height=38,
            fg_color=ACCENT_BLUE,
            hover_color=ACCENT_HOVER,
            command=self._new_chat,
        )
        self.new_chat_btn.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.model_mgr_btn = ctk.CTkButton(
            nav_actions,
            text="Model Manager",
            height=36,
            fg_color=BG_SURFACE,
            hover_color="#334155",
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=lambda: self._switch_view("models"),
        )
        self.model_mgr_btn.grid(row=1, column=0, sticky="ew")

        history_header = ctk.CTkLabel(
            self.sidebar,
            text="Chat History",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        history_header.grid(row=2, column=0, padx=16, pady=(8, 4), sticky="ew")

        self.chat_list_frame = ctk.CTkScrollableFrame(
            self.sidebar,
            fg_color="transparent",
        )
        self.chat_list_frame.grid(row=3, column=0, padx=8, pady=4, sticky="nsew")
        self.chat_list_frame.grid_columnconfigure(0, weight=1)

        # Sidebar footer: Loaded Model Status + Unload Button
        self.sidebar_footer = ctk.CTkFrame(
            self.sidebar,
            fg_color=BG_SURFACE,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.sidebar_footer.grid(row=4, column=0, padx=12, pady=12, sticky="ew")
        self.sidebar_footer.grid_columnconfigure(0, weight=1)

        self.loaded_status_label = ctk.CTkLabel(
            self.sidebar_footer,
            text="Model: Not loaded",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.loaded_status_label.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="ew")

        self.sidebar_unload_btn = ctk.CTkButton(
            self.sidebar_footer,
            text="Unload Model",
            height=30,
            fg_color="#334155",
            hover_color="#475569",
            state="disabled",
            command=self._unload_model,
        )
        self.sidebar_unload_btn.grid(row=1, column=0, padx=10, pady=(0, 8), sticky="ew")

        # ---- MAIN CONTENT AREA ----
        self.main_area = ctk.CTkFrame(self, fg_color=BG_APP, corner_radius=0)
        self.main_area.grid(row=0, column=1, sticky="nsew")
        self.main_area.grid_rowconfigure(1, weight=1)
        self.main_area.grid_columnconfigure(0, weight=1)

        self._build_topbar()
        self._build_chat_view()
        self._build_model_manager_view()
        self._switch_view("chat")

    def _build_topbar(self) -> None:
        self.topbar = ctk.CTkFrame(
            self.main_area,
            height=58,
            corner_radius=0,
            fg_color=BG_SIDEBAR,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.grid_columnconfigure(0, weight=1)

        self.topbar_title = ctk.CTkLabel(
            self.topbar,
            text="New Chat",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.topbar_title.grid(row=0, column=0, padx=18, pady=14, sticky="w")

        controls = ctk.CTkFrame(self.topbar, fg_color="transparent")
        controls.grid(row=0, column=1, padx=16, pady=10, sticky="e")

        self.model_selector = ctk.CTkOptionMenu(
            controls,
            values=["No ready models"],
            width=260,
            fg_color=BG_SURFACE,
            button_color="#334155",
            button_hover_color="#475569",
        )
        self.model_selector.grid(row=0, column=0, padx=(0, 8))

        self.load_model_btn = ctk.CTkButton(
            controls,
            text="Load Model",
            width=105,
            fg_color=ACCENT_BLUE,
            hover_color=ACCENT_HOVER,
            command=self._load_selected_model,
        )
        self.load_model_btn.grid(row=0, column=1, padx=(0, 8))

        self.unload_top_btn = ctk.CTkButton(
            controls,
            text="Unload Model",
            width=110,
            fg_color=BG_SURFACE,
            hover_color="#334155",
            border_width=1,
            border_color=BORDER_SUBTLE,
            state="disabled",
            command=self._unload_model,
        )
        self.unload_top_btn.grid(row=0, column=2, padx=(0, 8))

        self.settings_btn = ctk.CTkButton(
            controls,
            text="Settings",
            width=90,
            fg_color=BG_SURFACE,
            hover_color="#334155",
            border_width=1,
            border_color=BORDER_SUBTLE,
            command=self._toggle_settings_drawer,
        )
        self.settings_btn.grid(row=0, column=3)

    def _build_chat_view(self) -> None:
        self.chat_container = ctk.CTkFrame(self.main_area, fg_color=BG_APP)
        self.chat_container.grid_rowconfigure(1, weight=1)
        self.chat_container.grid_columnconfigure(0, weight=1)

        # Collapsible Inference Settings Panel
        self.settings_panel = ctk.CTkFrame(
            self.chat_container,
            fg_color=BG_SURFACE,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.settings_panel.grid_columnconfigure((0, 1, 2), weight=1)

        self._build_slider_group(
            self.settings_panel,
            col=0,
            label="max_length",
            var=self.max_length_var,
            from_=256,
            to=8192,
            is_int=True,
        )
        self._build_slider_group(
            self.settings_panel,
            col=1,
            label="temperature",
            var=self.temperature_var,
            from_=0.0,
            to=1.5,
            is_int=False,
        )
        self._build_slider_group(
            self.settings_panel,
            col=2,
            label="top_p",
            var=self.top_p_var,
            from_=0.1,
            to=1.0,
            is_int=False,
        )

        # Chat messages feed
        self.messages_scroll = ctk.CTkScrollableFrame(
            self.chat_container,
            fg_color=BG_APP,
        )
        self.messages_scroll.grid(row=1, column=0, padx=20, pady=(12, 8), sticky="nsew")
        self.messages_scroll.grid_columnconfigure(0, weight=1)

        # Bottom prompt composer
        composer = ctk.CTkFrame(
            self.chat_container,
            fg_color=BG_SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        composer.grid(row=2, column=0, padx=20, pady=(4, 18), sticky="ew")
        composer.grid_columnconfigure(0, weight=1)

        self.prompt_input = ctk.CTkTextbox(
            composer,
            height=84,
            fg_color=BG_SURFACE,
            text_color=TEXT_PRIMARY,
            border_width=0,
            font=ctk.CTkFont(size=14),
            wrap="word",
        )
        self.prompt_input.grid(row=0, column=0, padx=(12, 8), pady=10, sticky="ew")
        self.prompt_input.bind("<Return>", self._on_prompt_enter)

        btn_col = ctk.CTkFrame(composer, fg_color="transparent")
        btn_col.grid(row=0, column=1, padx=(0, 12), pady=10, sticky="ns")

        self.send_btn = ctk.CTkButton(
            btn_col,
            text="Send",
            width=120,
            height=38,
            fg_color=ACCENT_BLUE,
            hover_color=ACCENT_HOVER,
            command=self._send_message,
        )
        self.send_btn.grid(row=0, column=0, pady=(0, 6))

        self.stop_btn = ctk.CTkButton(
            btn_col,
            text="Stop Generating",
            width=120,
            height=34,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            state="disabled",
            command=self._stop_generation,
        )
        self.stop_btn.grid(row=1, column=0)

    def _build_slider_group(
        self,
        parent: ctk.CTkFrame,
        col: int,
        label: str,
        var: tk.Variable,
        from_: float,
        to: float,
        is_int: bool,
    ) -> None:
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=0, column=col, padx=14, pady=10, sticky="ew")
        box.grid_columnconfigure(0, weight=1)

        val_str = f"{int(var.get())}" if is_int else f"{float(var.get()):.2f}"
        title_lbl = ctk.CTkLabel(
            box,
            text=f"{label}: {val_str}",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        title_lbl.grid(row=0, column=0, sticky="w")

        def on_slide(value: float) -> None:
            if is_int:
                v = int(round(value / 64) * 64)
                var.set(v)
                title_lbl.configure(text=f"{label}: {v}")
                self.db.save_setting(label, str(v))
            else:
                v = round(value, 2)
                var.set(v)
                title_lbl.configure(text=f"{label}: {v:.2f}")
                self.db.save_setting(label, f"{v:.2f}")

        slider = ctk.CTkSlider(box, from_=from_, to=to, command=on_slide)
        slider.set(float(var.get()))
        slider.grid(row=1, column=0, pady=(4, 0), sticky="ew")

    def _build_model_manager_view(self) -> None:
        self.models_container = ctk.CTkScrollableFrame(self.main_area, fg_color=BG_APP)
        self.models_container.grid_columnconfigure(0, weight=1)

        header = ctk.CTkLabel(
            self.models_container,
            text=f"Model Manager & Downloader  ·  Storage: {get_models_root()}",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        header.grid(row=0, column=0, padx=20, pady=(16, 10), sticky="ew")

        # Active download progress card
        self.dl_card = ctk.CTkFrame(
            self.models_container,
            fg_color=BG_SURFACE,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.dl_card.grid(row=1, column=0, padx=20, pady=(0, 14), sticky="ew")
        self.dl_card.grid_columnconfigure(0, weight=1)

        self.dl_status_label = ctk.CTkLabel(
            self.dl_card,
            text="No active download",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.dl_status_label.grid(row=0, column=0, padx=14, pady=(10, 4), sticky="ew")

        self.dl_file_label = ctk.CTkLabel(
            self.dl_card,
            text="Select a preset or custom Hugging Face ONNX repository below.",
            font=ctk.CTkFont(size=12),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self.dl_file_label.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="ew")

        self.dl_progress_bar = ctk.CTkProgressBar(self.dl_card, height=12)
        self.dl_progress_bar.set(0)
        self.dl_progress_bar.grid(row=2, column=0, padx=14, pady=(0, 10), sticky="ew")

        dl_btn_row = ctk.CTkFrame(self.dl_card, fg_color="transparent")
        dl_btn_row.grid(row=3, column=0, padx=14, pady=(0, 12), sticky="w")

        self.pause_btn = ctk.CTkButton(
            dl_btn_row, text="Pause", width=90, state="disabled", command=self._pause_download
        )
        self.pause_btn.grid(row=0, column=0, padx=(0, 8))

        self.resume_btn = ctk.CTkButton(
            dl_btn_row, text="Resume", width=90, state="disabled", command=self._resume_download
        )
        self.resume_btn.grid(row=0, column=1, padx=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            dl_btn_row,
            text="Cancel",
            width=90,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            state="disabled",
            command=self._cancel_download,
        )
        self.cancel_btn.grid(row=0, column=2)

        # Preset int4 ONNX Coding Models
        presets_title = ctk.CTkLabel(
            self.models_container,
            text="Preset INT4 ONNX Coding Models",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        presets_title.grid(row=2, column=0, padx=20, pady=(4, 8), sticky="ew")

        presets_frame = ctk.CTkFrame(self.models_container, fg_color="transparent")
        presets_frame.grid(row=3, column=0, padx=20, pady=(0, 14), sticky="ew")
        presets_frame.grid_columnconfigure(0, weight=1)

        for idx, preset in enumerate(PRESET_MODELS):
            card = ctk.CTkFrame(
                presets_frame,
                fg_color=BG_SURFACE,
                corner_radius=8,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            card.grid(row=idx, column=0, pady=5, sticky="ew")
            card.grid_columnconfigure(0, weight=1)

            info = ctk.CTkLabel(
                card,
                text=(
                    f"{preset.display_name}  ·  {preset.approx_size}  ·  {preset.quantization}\n"
                    f"{preset.repo_id}"
                    + (f" / {preset.subfolder}" if preset.subfolder else "")
                    + f"\n{preset.description}"
                ),
                font=ctk.CTkFont(size=12),
                text_color=TEXT_PRIMARY,
                justify="left",
                anchor="w",
            )
            info.grid(row=0, column=0, padx=14, pady=10, sticky="w")

            dl_btn = ctk.CTkButton(
                card,
                text="Download",
                width=110,
                fg_color=ACCENT_BLUE,
                hover_color=ACCENT_HOVER,
                command=lambda p=preset: self._start_download(
                    p.model_name, p.repo_id, p.revision, p.subfolder
                ),
            )
            dl_btn.grid(row=0, column=1, padx=14, pady=10)

        # Custom Hugging Face Repo Downloader
        custom_card = ctk.CTkFrame(
            self.models_container,
            fg_color=BG_SURFACE,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        custom_card.grid(row=4, column=0, padx=20, pady=(4, 14), sticky="ew")
        custom_card.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            custom_card,
            text="Custom Hugging Face ONNX Repository",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, padx=14, pady=(10, 8), sticky="w")

        self.custom_repo_entry = ctk.CTkEntry(
            custom_card, placeholder_text="repo_id (e.g. microsoft/Phi-4-mini-instruct-onnx)"
        )
        self.custom_repo_entry.grid(row=1, column=0, padx=(14, 6), pady=6, sticky="ew")

        self.custom_sub_entry = ctk.CTkEntry(
            custom_card, placeholder_text="subfolder (optional, e.g. cpu_and_mobile/cpu-int4...)"
        )
        self.custom_sub_entry.grid(row=1, column=1, padx=(6, 14), pady=6, sticky="ew")

        self.custom_rev_entry = ctk.CTkEntry(custom_card, placeholder_text="revision (default: main)")
        self.custom_rev_entry.insert(0, "main")
        self.custom_rev_entry.grid(row=2, column=0, padx=(14, 6), pady=(4, 12), sticky="ew")

        custom_dl_btn = ctk.CTkButton(
            custom_card,
            text="Download Custom Model",
            fg_color=ACCENT_BLUE,
            hover_color=ACCENT_HOVER,
            command=self._start_custom_download,
        )
        custom_dl_btn.grid(row=2, column=1, padx=(6, 14), pady=(4, 12), sticky="ew")

        # Installed Local Models Section
        local_header = ctk.CTkFrame(self.models_container, fg_color="transparent")
        local_header.grid(row=5, column=0, padx=20, pady=(4, 6), sticky="ew")
        local_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            local_header,
            text="Downloaded Local Models",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            local_header,
            text="Refresh",
            width=80,
            fg_color=BG_SURFACE,
            hover_color="#334155",
            command=self._refresh_local_models,
        ).grid(row=0, column=1, sticky="e")

        self.local_models_list = ctk.CTkFrame(self.models_container, fg_color="transparent")
        self.local_models_list.grid(row=6, column=0, padx=20, pady=(0, 20), sticky="ew")
        self.local_models_list.grid_columnconfigure(0, weight=1)

    def _switch_view(self, view: str) -> None:
        self.active_view = view
        if view == "chat":
            self.models_container.grid_forget()
            self.chat_container.grid(row=1, column=0, sticky="nsew")
        else:
            self.chat_container.grid_forget()
            self.models_container.grid(row=1, column=0, sticky="nsew")
            self._refresh_local_models()

    def _toggle_settings_drawer(self) -> None:
        self.settings_visible = not self.settings_visible
        if self.settings_visible:
            self.settings_panel.grid(row=0, column=0, padx=20, pady=(12, 0), sticky="ew")
        else:
            self.settings_panel.grid_forget()

    def _new_chat(self) -> None:
        summary = self.db.create_chat(
            title="New Chat", model_name=self.engine.loaded_model_name
        )
        self._refresh_chat_list()
        self._open_chat(summary.id)
        self._switch_view("chat")

    def _open_chat(self, chat_id: str) -> None:
        self.current_chat_id = chat_id
        chats = self.db.list_chats()
        chat_title = next((c.title for c in chats if c.id == chat_id), "Chat")
        self.topbar_title.configure(text=chat_title)
        self._render_chat_messages()
        self._refresh_chat_list()

    def _delete_chat(self, chat_id: str) -> None:
        self.db.delete_chat(chat_id)
        chats = self.db.list_chats()
        if self.current_chat_id == chat_id:
            if chats:
                self._open_chat(chats[0].id)
            else:
                self._new_chat()
        else:
            self._refresh_chat_list()

    def _refresh_chat_list(self) -> None:
        for child in self.chat_list_frame.winfo_children():
            child.destroy()

        chats: list[ChatSummary] = self.db.list_chats()
        for idx, chat in enumerate(chats):
            row = ctk.CTkFrame(
                self.chat_list_frame,
                fg_color=BG_SURFACE if chat.id == self.current_chat_id else "transparent",
                corner_radius=6,
            )
            row.grid(row=idx, column=0, pady=2, sticky="ew")
            row.grid_columnconfigure(0, weight=1)

            btn = ctk.CTkButton(
                row,
                text=chat.title,
                anchor="w",
                height=32,
                fg_color="transparent",
                hover_color="#334155",
                text_color=TEXT_PRIMARY if chat.id == self.current_chat_id else TEXT_MUTED,
                command=lambda cid=chat.id: (self._open_chat(cid), self._switch_view("chat")),
            )
            btn.grid(row=0, column=0, sticky="ew")

            del_btn = ctk.CTkButton(
                row,
                text="×",
                width=28,
                height=28,
                fg_color="transparent",
                hover_color="#7F1D1D",
                text_color=TEXT_MUTED,
                command=lambda cid=chat.id: self._delete_chat(cid),
            )
            del_btn.grid(row=0, column=1, padx=(2, 4))

    def _render_chat_messages(self) -> None:
        for child in self.messages_scroll.winfo_children():
            child.destroy()

        if not self.current_chat_id:
            return

        msgs = self.db.get_chat_messages(self.current_chat_id)
        if not msgs:
            empty = ctk.CTkLabel(
                self.messages_scroll,
                text=(
                    "OfflineCoder Ready\n\n"
                    "1. Open Model Manager to download an INT4 ONNX model.\n"
                    "2. Select the downloaded model above and click Load Model.\n"
                    "3. Ask coding questions with 100% offline local inference."
                ),
                font=ctk.CTkFont(size=14),
                text_color=TEXT_MUTED,
                justify="center",
            )
            empty.grid(row=0, column=0, pady=80)
            return

        for idx, msg in enumerate(msgs):
            self._append_message_widget(idx, msg.role, msg.content)

    def _append_message_widget(self, row_idx: int, role: str, content: str) -> None:
        is_user = role == "user"
        card = ctk.CTkFrame(
            self.messages_scroll,
            fg_color="#1D4ED8" if is_user else BG_SURFACE,
            corner_radius=10,
            border_width=0 if is_user else 1,
            border_color=BORDER_SUBTLE,
        )
        card.grid(
            row=row_idx,
            column=0,
            padx=(120, 8) if is_user else (8, 40),
            pady=6,
            sticky="e" if is_user else "ew",
        )
        card.grid_columnconfigure(0, weight=1)

        if is_user:
            lbl = ctk.CTkLabel(
                card,
                text=content,
                font=ctk.CTkFont(size=14),
                text_color="#FFFFFF",
                justify="left",
                wraplength=760,
                anchor="w",
            )
            lbl.grid(row=0, column=0, padx=14, pady=10, sticky="w")
            return

        segments = parse_markdown_segments(content)
        for seg_idx, (kind, lang, body) in enumerate(segments):
            if kind == "text":
                prose_lbl = ctk.CTkLabel(
                    card,
                    text=body,
                    font=ctk.CTkFont(size=14),
                    text_color=TEXT_PRIMARY,
                    justify="left",
                    wraplength=820,
                    anchor="w",
                )
                prose_lbl.grid(row=seg_idx, column=0, padx=14, pady=(10, 6), sticky="ew")
            else:
                code_box = ctk.CTkFrame(
                    card,
                    fg_color=BG_CODE,
                    corner_radius=8,
                    border_width=1,
                    border_color=BORDER_SUBTLE,
                )
                code_box.grid(row=seg_idx, column=0, padx=14, pady=6, sticky="ew")
                code_box.grid_columnconfigure(0, weight=1)

                code_hdr = ctk.CTkFrame(code_box, fg_color="#161F33", corner_radius=0, height=30)
                code_hdr.grid(row=0, column=0, sticky="ew")
                code_hdr.grid_columnconfigure(0, weight=1)

                ctk.CTkLabel(
                    code_hdr,
                    text=lang,
                    font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
                    text_color=TEXT_MUTED,
                ).grid(row=0, column=0, padx=10, pady=4, sticky="w")

                copy_btn = ctk.CTkButton(
                    code_hdr,
                    text="Copy Code",
                    width=84,
                    height=22,
                    font=ctk.CTkFont(size=11),
                    fg_color="#334155",
                    hover_color="#475569",
                )
                copy_btn.configure(
                    command=lambda c=body, b=copy_btn: self._copy_code_to_clipboard(c, b)
                )
                copy_btn.grid(row=0, column=1, padx=8, pady=4, sticky="e")

                line_count = max(2, min(28, body.count("\n") + 1))
                code_text = ctk.CTkTextbox(
                    code_box,
                    height=line_count * 20 + 12,
                    fg_color=BG_CODE,
                    text_color="#E2E8F0",
                    font=ctk.CTkFont(family="Consolas", size=13),
                    wrap="none",
                    border_width=0,
                )
                code_text.insert("1.0", body)
                code_text.configure(state="disabled")
                code_text.grid(row=1, column=0, padx=8, pady=6, sticky="ew")

    def _copy_code_to_clipboard(self, code: str, button: ctk.CTkButton) -> None:
        self.clipboard_clear()
        self.clipboard_append(code)
        button.configure(text="Copied")
        self.after(1500, lambda: button.configure(text="Copy Code"))

    def _on_prompt_enter(self, event: tk.Event) -> Optional[str]:
        if event.state & 0x0001:  # Shift+Enter inserts newline
            return None
        self._send_message()
        return "break"

    def _send_message(self) -> None:
        if self.is_generating or not self.current_chat_id:
            return

        prompt = self.prompt_input.get("1.0", "end").strip()
        if not prompt:
            return

        if not self.engine.is_loaded:
            messagebox.showwarning(
                "No Model Loaded",
                "Load a downloaded ONNX model from the top bar (or download one in Model Manager) first.",
            )
            return

        self.prompt_input.delete("1.0", "end")
        self.db.add_message(self.current_chat_id, "user", prompt)

        existing = self.db.get_chat_messages(self.current_chat_id)
        if len(existing) == 1:
            self.db.update_chat_title(self.current_chat_id, prompt[:44])
            self.topbar_title.configure(text=prompt[:44])
            self._refresh_chat_list()

        self._render_chat_messages()

        # Prepare streaming output box
        self.is_generating = True
        self.streaming_text_buffer = ""
        self.stop_event = threading.Event()
        self.send_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")

        stream_card = ctk.CTkFrame(
            self.messages_scroll,
            fg_color=BG_SURFACE,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        stream_card.grid(row=len(existing), column=0, padx=(8, 40), pady=6, sticky="ew")
        stream_card.grid_columnconfigure(0, weight=1)

        self.streaming_box = ctk.CTkTextbox(
            stream_card,
            height=180,
            fg_color=BG_SURFACE,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14),
            wrap="word",
            border_width=0,
        )
        self.streaming_box.grid(row=0, column=0, padx=12, pady=10, sticky="ew")
        self.streaming_box.insert("1.0", "Generating...")
        self.streaming_box.configure(state="disabled")

        history_payload = [
            {"role": m.role, "content": m.content}
            for m in existing[-12:]
        ]

        self.engine.generate_stream_async(
            messages=history_payload,
            max_length=self.max_length_var.get(),
            temperature=self.temperature_var.get(),
            top_p=self.top_p_var.get(),
            stop_event=self.stop_event,
            on_token=lambda tok: self.token_queue.put(("token", tok)),
            on_complete=lambda stopped: self.token_queue.put(
                ("done", "stopped" if stopped else "ok")
            ),
            on_error=lambda err: self.token_queue.put(("error", err)),
        )

    def _stop_generation(self) -> None:
        if self.stop_event:
            self.stop_event.set()

    def _load_selected_model(self) -> None:
        selected = self.model_selector.get()
        match = next((m for m in self.local_models if m.model_name == selected and m.ready), None)
        if not match:
            messagebox.showinfo(
                "No Ready Model",
                "Download a model in Model Manager before loading.",
            )
            return

        self.load_model_btn.configure(state="disabled", text="Loading...")
        self.update_idletasks()
        try:
            self.engine.load_model(match.path, match.model_name)
            self.db.save_setting("last_model", match.model_name)
            self.loaded_status_label.configure(
                text=f"Model: {match.model_name}", text_color="#4ADE80"
            )
            self.sidebar_unload_btn.configure(state="normal")
            self.unload_top_btn.configure(state="normal")
            if self.current_chat_id:
                self.db.update_chat_model(self.current_chat_id, match.model_name)
        except Exception as exc:
            messagebox.showerror("Model Load Failed", str(exc))
        finally:
            self.load_model_btn.configure(state="normal", text="Load Model")

    def _unload_model(self) -> None:
        if self.is_generating:
            self._stop_generation()
        self.engine.unload_model()
        self.loaded_status_label.configure(text="Model: Not loaded", text_color=TEXT_MUTED)
        self.sidebar_unload_btn.configure(state="disabled")
        self.unload_top_btn.configure(state="disabled")

    def _refresh_local_models(self) -> None:
        self.local_models = list_local_models()
        ready_names = [m.model_name for m in self.local_models if m.ready]
        if ready_names:
            self.model_selector.configure(values=ready_names)
            if self.model_selector.get() not in ready_names:
                self.model_selector.set(ready_names[0])
        else:
            self.model_selector.configure(values=["No ready models"])
            self.model_selector.set("No ready models")

        for child in self.local_models_list.winfo_children():
            child.destroy()

        if not self.local_models:
            ctk.CTkLabel(
                self.local_models_list,
                text="No models downloaded yet.",
                text_color=TEXT_MUTED,
            ).grid(row=0, column=0, pady=12, sticky="w")
            return

        for idx, m in enumerate(self.local_models):
            row = ctk.CTkFrame(
                self.local_models_list,
                fg_color=BG_SURFACE,
                corner_radius=8,
                border_width=1,
                border_color=BORDER_SUBTLE,
            )
            row.grid(row=idx, column=0, pady=4, sticky="ew")
            row.grid_columnconfigure(0, weight=1)

            state_text = "Ready" if m.ready else "Incomplete (.part)"
            ctk.CTkLabel(
                row,
                text=f"{m.model_name}  ·  {m.size_mb:.1f} MB  ·  {state_text}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=TEXT_PRIMARY,
                anchor="w",
            ).grid(row=0, column=0, padx=14, pady=10, sticky="w")

            btn_col = 1
            if m.has_partial_files and m.repo_id:
                ctk.CTkButton(
                    row,
                    text="Resume",
                    width=85,
                    fg_color=ACCENT_BLUE,
                    command=lambda info=m: self._start_download(
                        info.model_name, info.repo_id, info.revision, info.subfolder
                    ),
                ).grid(row=0, column=btn_col, padx=6, pady=8)
                btn_col += 1
            elif m.ready:
                ctk.CTkButton(
                    row,
                    text="Use in Chat",
                    width=95,
                    fg_color=ACCENT_BLUE,
                    command=lambda name=m.model_name: (
                        self.model_selector.set(name),
                        self._load_selected_model(),
                        self._switch_view("chat"),
                    ),
                ).grid(row=0, column=btn_col, padx=6, pady=8)
                btn_col += 1

            ctk.CTkButton(
                row,
                text="Delete",
                width=80,
                fg_color="#DC2626",
                hover_color="#B91C1C",
                command=lambda name=m.model_name: self._delete_local_model(name),
            ).grid(row=0, column=btn_col, padx=(4, 12), pady=8)

    def _delete_local_model(self, model_name: str) -> None:
        if not messagebox.askyesno(
            "Delete Model", f"Delete '{model_name}' and all its local files from disk?"
        ):
            return
        if self.engine.loaded_model_name == model_name:
            self._unload_model()
        delete_local_model(model_name)
        self._refresh_local_models()

    def _start_custom_download(self) -> None:
        repo_id = self.custom_repo_entry.get().strip()
        subfolder = self.custom_sub_entry.get().strip()
        revision = self.custom_rev_entry.get().strip() or "main"
        if not repo_id:
            messagebox.showwarning("Missing Repo ID", "Enter a Hugging Face repo_id.")
            return
        model_name = repo_id.split("/")[-1]
        if subfolder:
            model_name = f"{model_name}-{subfolder.split('/')[-1]}"
        self._start_download(model_name, repo_id, revision, subfolder)

    def _start_download(
        self, model_name: str, repo_id: str, revision: str, subfolder: str
    ) -> None:
        try:
            self.downloader.start_download(
                model_name=model_name,
                repo_id=repo_id,
                revision=revision,
                subfolder=subfolder,
                on_progress=lambda prog: self.download_queue.put(prog),
            )
            self.pause_btn.configure(state="normal")
            self.resume_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
        except Exception as exc:
            messagebox.showerror("Download Error", str(exc))

    def _pause_download(self) -> None:
        self.downloader.pause()
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="normal")

    def _resume_download(self) -> None:
        self.downloader.resume()
        self.pause_btn.configure(state="normal")
        self.resume_btn.configure(state="disabled")

    def _cancel_download(self) -> None:
        self.downloader.cancel()

    def _poll_queues(self) -> None:
        # Drain inference token events
        while not self.token_queue.empty():
            kind, payload = self.token_queue.get_nowait()
            if kind == "token":
                if not self.streaming_text_buffer and self.streaming_box is not None:
                    self.streaming_box.configure(state="normal")
                    self.streaming_box.delete("1.0", "end")
                    self.streaming_box.configure(state="disabled")
                self.streaming_text_buffer += payload
                if self.streaming_box is not None:
                    self.streaming_box.configure(state="normal")
                    self.streaming_box.insert("end", payload)
                    self.streaming_box.see("end")
                    self.streaming_box.configure(state="disabled")
            elif kind == "done":
                final_text = self.streaming_text_buffer.strip() or "(Stopped before output)"
                if self.current_chat_id:
                    self.db.add_message(self.current_chat_id, "assistant", final_text)
                self._finish_generation()
            elif kind == "error":
                self._finish_generation()
                messagebox.showerror("Inference Error", payload)

        # Drain download progress events
        while not self.download_queue.empty():
            prog = self.download_queue.get_nowait()
            dl_mb = prog.downloaded_bytes / (1024 * 1024)
            tot_mb = prog.total_bytes / (1024 * 1024)
            self.dl_progress_bar.set(max(0.0, min(1.0, prog.percent / 100.0)))

            if prog.status in ("fetching", "downloading", "paused"):
                state_word = prog.status.capitalize()
                self.dl_status_label.configure(
                    text=(
                        f"{state_word}: {prog.model_name}  ·  "
                        f"{prog.percent:.1f}%  ·  {dl_mb:.1f} / {tot_mb:.1f} MB"
                        + (f"  ·  {prog.speed_mbps:.2f} MB/s" if prog.speed_mbps > 0 else "")
                    )
                )
                self.dl_file_label.configure(
                    text=f"File ({prog.files_done}/{prog.files_total}): {prog.current_file}"
                )
            elif prog.status == "completed":
                self.dl_status_label.configure(
                    text=f"Completed: {prog.model_name} ({tot_mb:.1f} MB)"
                )
                self.dl_file_label.configure(text="Ready to load in Chat.")
                self._reset_dl_buttons()
                self._refresh_local_models()
            elif prog.status == "cancelled":
                self.dl_status_label.configure(text=f"Cancelled: {prog.model_name}")
                self.dl_file_label.configure(text="Temporary .part files cleaned up.")
                self.dl_progress_bar.set(0)
                self._reset_dl_buttons()
                self._refresh_local_models()
            elif prog.status == "error":
                self.dl_status_label.configure(text=f"Error: {prog.model_name}")
                self.dl_file_label.configure(text=prog.error_message)
                self._reset_dl_buttons()
                self._refresh_local_models()

        self.after(40, self._poll_queues)

    def _finish_generation(self) -> None:
        self.is_generating = False
        self.streaming_box = None
        self.send_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._render_chat_messages()

    def _reset_dl_buttons(self) -> None:
        self.pause_btn.configure(state="disabled")
        self.resume_btn.configure(state="disabled")
        self.cancel_btn.configure(state="disabled")


if __name__ == "__main__":
    app = OfflineCoderApp()
    app.mainloop()
