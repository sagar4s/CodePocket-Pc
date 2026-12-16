import React, { useEffect, useRef, useState } from 'react';
import {
  Code2,
  FolderDown,
  MessageSquare,
  Plus,
  Send,
  SlidersHorizontal,
  Square,
  Trash2,
} from 'lucide-react';
import { DeliverablesView } from './components/DeliverablesView';
import { MarkdownMessage } from './components/MarkdownMessage';
import { ModelManagerView } from './components/ModelManagerView';
import { PRESET_MODELS } from './data/deliverables';
import {
  ActiveDownloadState,
  ChatSession,
  HfRemoteFile,
  InferenceSettings,
  LocalModelRecord,
} from './types';
import { buildLocalPreviewResponse } from './utils/offlineSimulator';

type AppView = 'chat' | 'models' | 'deliverables';

const STORAGE_CHATS_KEY = 'offlinecoder_chats_v1';
const STORAGE_MODELS_KEY = 'offlinecoder_models_v1';
const STORAGE_SETTINGS_KEY = 'offlinecoder_settings_v1';

const DEFAULT_MODEL_RECORDS: LocalModelRecord[] = [
  {
    modelName: PRESET_MODELS[0].modelName,
    repoId: PRESET_MODELS[0].repoId,
    revision: PRESET_MODELS[0].revision,
    subfolder: PRESET_MODELS[0].subfolder,
    totalBytes: 2540 * 1024 * 1024,
    downloadedBytes: 2540 * 1024 * 1024,
    status: 'ready',
    files: [
      { path: 'genai_config.json', relativePath: 'genai_config.json', size: 1842 },
      { path: 'model.onnx', relativePath: 'model.onnx', size: 220 * 1024 * 1024 },
      { path: 'model.onnx.data', relativePath: 'model.onnx.data', size: 2315 * 1024 * 1024 },
      { path: 'tokenizer.json', relativePath: 'tokenizer.json', size: 4.1 * 1024 * 1024 },
    ],
  },
];

const DEFAULT_CHATS: ChatSession[] = [
  {
    id: 'welcome-chat',
    title: 'Resumable HTTP Range Downloader',
    modelName: PRESET_MODELS[0].modelName,
    updatedAt: new Date().toISOString(),
    messages: [
      {
        id: 'm1',
        role: 'user',
        content: 'Show me how OfflineCoder resumes Hugging Face ONNX downloads with .part files.',
        createdAt: new Date().toISOString(),
      },
      {
        id: 'm2',
        role: 'assistant',
        content: buildLocalPreviewResponse(
          'range download resume',
          PRESET_MODELS[0].modelName,
          { maxLength: 2048, temperature: 0.2, topP: 0.95 }
        ),
        createdAt: new Date().toISOString(),
      },
    ],
  },
];

const STARTER_PROMPTS = [
  'Write a thread-safe SQLite helper class in Python for local chat storage.',
  'Explain how HTTP Range headers and .part files make large model downloads resumable.',
  'Create a clean dataclass utility in Python to benchmark token throughput.',
];

export default function App() {
  const [activeView, setActiveView] = useState<AppView>('chat');
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [chats, setChats] = useState<ChatSession[]>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_CHATS_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch {
      // ignore storage errors
    }
    return DEFAULT_CHATS;
  });

  const [activeChatId, setActiveChatId] = useState<string>(() => chats[0]?.id || 'welcome-chat');

  const [localModels, setLocalModels] = useState<LocalModelRecord[]>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_MODELS_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) return parsed;
      }
    } catch {
      // ignore
    }
    return DEFAULT_MODEL_RECORDS;
  });

  const [settings, setSettings] = useState<InferenceSettings>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_SETTINGS_KEY);
      if (raw) return JSON.parse(raw);
    } catch {
      // ignore
    }
    return { maxLength: 2048, temperature: 0.2, topP: 0.95 };
  });

  const readyModels = localModels.filter((m) => m.status === 'ready');
  const [selectedModelName, setSelectedModelName] = useState<string>(
    () => readyModels[0]?.modelName || ''
  );
  const [loadedModelName, setLoadedModelName] = useState<string>(
    () => readyModels[0]?.modelName || ''
  );

  // Prompt & Streaming State
  const [promptInput, setPromptInput] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [streamingContent, setStreamingContent] = useState('');
  const streamTimerRef = useRef<number | null>(null);
  const stopRequestedRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  // Model Download Simulation State (mirrors hf_downloader.py progress)
  const [activeDownload, setActiveDownload] = useState<ActiveDownloadState | null>(null);
  const dlTimerRef = useRef<number | null>(null);
  const dlFilesRef = useRef<HfRemoteFile[]>([]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_CHATS_KEY, JSON.stringify(chats));
    } catch {
      // ignore
    }
  }, [chats]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_MODELS_KEY, JSON.stringify(localModels));
    } catch {
      // ignore
    }
  }, [localModels]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_SETTINGS_KEY, JSON.stringify(settings));
    } catch {
      // ignore
    }
  }, [settings]);

  useEffect(() => {
    if (readyModels.length > 0 && !readyModels.some((m) => m.modelName === selectedModelName)) {
      setSelectedModelName(readyModels[0].modelName);
    } else if (readyModels.length === 0) {
      setSelectedModelName('');
    }
  }, [localModels, selectedModelName, readyModels]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chats, activeChatId, streamingContent]);

  useEffect(() => {
    return () => {
      if (streamTimerRef.current) window.clearInterval(streamTimerRef.current);
      if (dlTimerRef.current) window.clearInterval(dlTimerRef.current);
    };
  }, []);

  const activeChat = chats.find((c) => c.id === activeChatId) || chats[0];

  const handleNewChat = () => {
    const newId = `chat-${Date.now()}`;
    const newSession: ChatSession = {
      id: newId,
      title: 'New Chat',
      modelName: loadedModelName,
      messages: [],
      updatedAt: new Date().toISOString(),
    };
    setChats((prev) => [newSession, ...prev]);
    setActiveChatId(newId);
    setActiveView('chat');
  };

  const handleDeleteChat = (chatId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const remaining = chats.filter((c) => c.id !== chatId);
    if (remaining.length === 0) {
      const fresh: ChatSession = {
        id: `chat-${Date.now()}`,
        title: 'New Chat',
        modelName: loadedModelName,
        messages: [],
        updatedAt: new Date().toISOString(),
      };
      setChats([fresh]);
      setActiveChatId(fresh.id);
    } else {
      setChats(remaining);
      if (activeChatId === chatId) {
        setActiveChatId(remaining[0].id);
      }
    }
  };

  const handleLoadModel = () => {
    if (!selectedModelName) return;
    setLoadedModelName(selectedModelName);
  };

  const handleUnloadModel = () => {
    if (isGenerating) {
      stopRequestedRef.current = true;
    }
    setLoadedModelName('');
  };

  const finalizeStream = (chatId: string, fullText: string) => {
    if (streamTimerRef.current) {
      window.clearInterval(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    const contentToSave = fullText.trim() || '(Generation stopped)';
    setChats((prev) =>
      prev.map((c) =>
        c.id === chatId
          ? {
              ...c,
              updatedAt: new Date().toISOString(),
              messages: [
                ...c.messages,
                {
                  id: `msg-${Date.now()}`,
                  role: 'assistant',
                  content: contentToSave,
                  createdAt: new Date().toISOString(),
                },
              ],
            }
          : c
      )
    );
    setIsGenerating(false);
    setStreamingContent('');
  };

  const sendPrompt = (overridePrompt?: string) => {
    const text = (overridePrompt ?? promptInput).trim();
    if (!text || isGenerating || !activeChat || !loadedModelName) return;

    if (!overridePrompt) setPromptInput('');
    const targetChatId = activeChat.id;

    const userMsg = {
      id: `msg-${Date.now()}`,
      role: 'user' as const,
      content: text,
      createdAt: new Date().toISOString(),
    };

    setChats((prev) =>
      prev.map((c) => {
        if (c.id !== targetChatId) return c;
        const isFirst = c.messages.length === 0;
        return {
          ...c,
          title: isFirst ? text.slice(0, 44) : c.title,
          modelName: loadedModelName,
          updatedAt: new Date().toISOString(),
          messages: [...c.messages, userMsg],
        };
      })
    );

    const responseText = buildLocalPreviewResponse(text, loadedModelName, settings);
    const tokens = responseText.split(/(\s+)/);
    let idx = 0;
    let accumulated = '';

    stopRequestedRef.current = false;
    setIsGenerating(true);
    setStreamingContent('');

    streamTimerRef.current = window.setInterval(() => {
      if (stopRequestedRef.current || idx >= tokens.length) {
        finalizeStream(targetChatId, accumulated);
        return;
      }
      const chunk = tokens.slice(idx, idx + 2).join('');
      idx += 2;
      accumulated += chunk;
      setStreamingContent(accumulated);
    }, 24);
  };

  const handleStopGenerating = () => {
    stopRequestedRef.current = true;
  };

  // Resumable Download Simulation matching hf_downloader.py (.part + HTTP Range)
  const runDownloadLoop = (
    modelName: string,
    repoId: string,
    revision: string,
    subfolder: string,
    files: HfRemoteFile[],
    startBytes: number
  ) => {
    if (dlTimerRef.current) window.clearInterval(dlTimerRef.current);

    const totalBytes =
      files.reduce((sum, f) => sum + f.size, 0) || 1800 * 1024 * 1024;
    let downloaded = startBytes;
    dlFilesRef.current = files;

    dlTimerRef.current = window.setInterval(() => {
      const stepBytes = 38 * 1024 * 1024; // simulated stream chunk
      downloaded = Math.min(totalBytes, downloaded + stepBytes);
      const pct = (downloaded / totalBytes) * 100;

      // Determine which file is currently being written to .part
      let running = 0;
      let filesDone = 0;
      let currentFile = files[files.length - 1]?.relativePath || 'model.onnx';
      for (const f of files) {
        running += f.size;
        if (downloaded >= running) {
          filesDone += 1;
        } else {
          currentFile = `${f.relativePath}.part`;
          break;
        }
      }

      if (downloaded >= totalBytes) {
        if (dlTimerRef.current) window.clearInterval(dlTimerRef.current);
        dlTimerRef.current = null;

        setActiveDownload({
          modelName,
          repoId,
          revision,
          subfolder,
          status: 'completed',
          percent: 100,
          downloadedBytes: totalBytes,
          totalBytes,
          currentFile: 'All files verified',
          filesDone: files.length,
          filesTotal: files.length,
          speedMbps: 0,
        });

        setLocalModels((prev) => {
          const rest = prev.filter((m) => m.modelName !== modelName);
          return [
            {
              modelName,
              repoId,
              revision,
              subfolder,
              totalBytes,
              downloadedBytes: totalBytes,
              status: 'ready',
              files,
            },
            ...rest,
          ];
        });
        return;
      }

      setActiveDownload({
        modelName,
        repoId,
        revision,
        subfolder,
        status: 'downloading',
        percent: pct,
        downloadedBytes: downloaded,
        totalBytes,
        currentFile,
        filesDone,
        filesTotal: files.length,
        speedMbps: 46.4,
      });

      setLocalModels((prev) => {
        const rest = prev.filter((m) => m.modelName !== modelName);
        return [
          {
            modelName,
            repoId,
            revision,
            subfolder,
            totalBytes,
            downloadedBytes: downloaded,
            status: 'paused',
            files,
          },
          ...rest,
        ];
      });
    }, 150);
  };

  const handleStartDownload = (
    modelName: string,
    repoId: string,
    revision: string,
    subfolder: string,
    prefetchedFiles?: HfRemoteFile[]
  ) => {
    const files: HfRemoteFile[] =
      prefetchedFiles && prefetchedFiles.length > 0
        ? prefetchedFiles
        : [
            { path: 'genai_config.json', relativePath: 'genai_config.json', size: 2048 },
            { path: 'tokenizer.json', relativePath: 'tokenizer.json', size: 4 * 1024 * 1024 },
            { path: 'model.onnx', relativePath: 'model.onnx', size: 180 * 1024 * 1024 },
            { path: 'model.onnx.data', relativePath: 'model.onnx.data', size: 1650 * 1024 * 1024 },
          ];

    const existing = localModels.find((m) => m.modelName === modelName);
    const resumeOffset =
      existing && existing.status === 'paused' ? existing.downloadedBytes : 0;

    runDownloadLoop(modelName, repoId, revision, subfolder, files, resumeOffset);
  };

  const handlePauseDownload = () => {
    if (dlTimerRef.current) {
      window.clearInterval(dlTimerRef.current);
      dlTimerRef.current = null;
    }
    setActiveDownload((prev) =>
      prev ? { ...prev, status: 'paused', speedMbps: 0 } : null
    );
  };

  const handleResumeDownload = () => {
    if (!activeDownload) return;
    runDownloadLoop(
      activeDownload.modelName,
      activeDownload.repoId,
      activeDownload.revision,
      activeDownload.subfolder,
      dlFilesRef.current,
      activeDownload.downloadedBytes
    );
  };

  const handleCancelDownload = () => {
    if (dlTimerRef.current) {
      window.clearInterval(dlTimerRef.current);
      dlTimerRef.current = null;
    }
    if (activeDownload) {
      setLocalModels((prev) =>
        prev.filter((m) => m.modelName !== activeDownload.modelName || m.status === 'ready')
      );
    }
    setActiveDownload((prev) =>
      prev
        ? {
            ...prev,
            status: 'cancelled',
            percent: 0,
            downloadedBytes: 0,
            currentFile: 'Cancelled (.part files removed)',
            speedMbps: 0,
          }
        : null
    );
  };

  const handleDeleteModel = (modelName: string) => {
    if (loadedModelName === modelName) {
      handleUnloadModel();
    }
    setLocalModels((prev) => prev.filter((m) => m.modelName !== modelName));
  };

  const handleLoadModelInChat = (modelName: string) => {
    setSelectedModelName(modelName);
    setLoadedModelName(modelName);
    setActiveView('chat');
  };

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#0B1120] text-slate-100">
      {/* Left Sidebar (260px) */}
      <aside className="flex w-[260px] shrink-0 flex-col border-r border-[#263248] bg-[#111827]">
        <div className="px-4 pt-5 pb-3">
          <div className="text-lg font-bold tracking-tight text-white">OfflineCoder</div>
          <div className="mt-0.5 text-xs text-slate-400">
            Windows ONNX Coding Studio
          </div>
        </div>

        <div className="space-y-2 px-3 pb-3">
          <button
            type="button"
            onClick={handleNewChat}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-500 whitespace-nowrap cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            <span>New Chat</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveView('models')}
            className={`flex w-full items-center gap-2.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
              activeView === 'models'
                ? 'border-blue-500/60 bg-[#161F33] text-white'
                : 'border-[#263248] bg-[#161F33]/60 text-slate-300 hover:bg-[#1E293B]'
            }`}
          >
            <FolderDown className="h-4 w-4 text-blue-400 shrink-0" />
            <span>Model Manager</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveView('deliverables')}
            className={`flex w-full items-center gap-2.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap cursor-pointer ${
              activeView === 'deliverables'
                ? 'border-blue-500/60 bg-[#161F33] text-white'
                : 'border-[#263248] bg-[#161F33]/60 text-slate-300 hover:bg-[#1E293B]'
            }`}
          >
            <Code2 className="h-4 w-4 text-emerald-400 shrink-0" />
            <span>Python Desktop Code</span>
          </button>
        </div>

        <div className="px-4 pt-2 pb-1.5 text-[11px] font-semibold tracking-wide text-slate-500">
          Chat History
        </div>

        <div className="flex-1 overflow-y-auto px-2 space-y-0.5">
          {chats.map((chat) => {
            const isSelected = activeView === 'chat' && chat.id === activeChat?.id;
            return (
              <div
                key={chat.id}
                onClick={() => {
                  setActiveChatId(chat.id);
                  setActiveView('chat');
                }}
                className={`group flex items-center justify-between rounded-lg px-2.5 py-2 text-xs transition-colors cursor-pointer ${
                  isSelected
                    ? 'bg-[#1E293B] text-white font-medium'
                    : 'text-slate-400 hover:bg-[#161F33] hover:text-slate-200'
                }`}
              >
                <div className="flex min-w-0 items-center gap-2">
                  <MessageSquare className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                  <span className="truncate">{chat.title}</span>
                </div>
                <button
                  type="button"
                  aria-label={`Delete ${chat.title}`}
                  onClick={(e) => handleDeleteChat(chat.id, e)}
                  className="ml-1 rounded p-1 text-slate-500 opacity-0 transition-opacity hover:bg-rose-950/60 hover:text-rose-400 group-hover:opacity-100 cursor-pointer"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            );
          })}
        </div>

        {/* Loaded Model Footer */}
        <div className="m-3 rounded-lg border border-[#263248] bg-[#161F33] p-3 space-y-2.5">
          <div className="text-xs">
            <div className="text-slate-400">Local Engine</div>
            <div
              className={`mt-0.5 truncate font-mono text-[11px] font-medium ${
                loadedModelName ? 'text-emerald-400' : 'text-slate-400'
              }`}
              title={loadedModelName || 'Not loaded'}
            >
              {loadedModelName || 'No model loaded'}
            </div>
          </div>
          <button
            type="button"
            disabled={!loadedModelName}
            onClick={handleUnloadModel}
            className="w-full rounded-md border border-[#2E3C57] bg-[#1E293B] px-2.5 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-[#27364F] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
          >
            Unload Model
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex min-w-0 flex-1 flex-col bg-[#0B1120]">
        {/* Top Bar */}
        <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[#263248] bg-[#111827] px-6">
          <h1 className="min-w-0 truncate text-sm font-semibold text-white">
            {activeView === 'chat'
              ? activeChat?.title || 'New Chat'
              : activeView === 'models'
              ? 'Hugging Face ONNX Model Manager'
              : 'Windows Desktop Deliverables'}
          </h1>

          <div className="flex items-center gap-2.5 shrink-0">
            <select
              aria-label="Select local ONNX model"
              value={selectedModelName}
              onChange={(e) => setSelectedModelName(e.target.value)}
              className="max-w-[230px] rounded-lg border border-[#263248] bg-[#161F33] px-3 py-1.5 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
            >
              {readyModels.length === 0 ? (
                <option value="">No ready models</option>
              ) : (
                readyModels.map((m) => (
                  <option key={m.modelName} value={m.modelName}>
                    {m.modelName}
                  </option>
                ))
              )}
            </select>

            <button
              type="button"
              disabled={!selectedModelName}
              onClick={handleLoadModel}
              className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap shrink-0 cursor-pointer"
            >
              {loadedModelName && loadedModelName === selectedModelName
                ? 'Loaded'
                : 'Load Model'}
            </button>

            <button
              type="button"
              disabled={!loadedModelName}
              onClick={handleUnloadModel}
              className="rounded-lg border border-[#263248] bg-[#161F33] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-[#1E293B] disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap shrink-0 cursor-pointer"
            >
              Unload Model
            </button>

            <button
              type="button"
              onClick={() => {
                if (activeView !== 'chat') setActiveView('chat');
                setSettingsOpen((s) => !s);
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                settingsOpen && activeView === 'chat'
                  ? 'border-blue-500/60 bg-[#1E293B] text-white'
                  : 'border-[#263248] bg-[#161F33] text-slate-300 hover:bg-[#1E293B]'
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Settings</span>
            </button>
          </div>
        </header>

        {/* Active View */}
        {activeView === 'models' ? (
          <ModelManagerView
            activeDownload={activeDownload}
            localModels={localModels}
            loadedModelName={loadedModelName}
            onStartDownload={handleStartDownload}
            onPauseDownload={handlePauseDownload}
            onResumeDownload={handleResumeDownload}
            onCancelDownload={handleCancelDownload}
            onLoadModelInChat={handleLoadModelInChat}
            onDeleteModel={handleDeleteModel}
          />
        ) : activeView === 'deliverables' ? (
          <DeliverablesView />
        ) : (
          <div className="flex min-h-0 flex-1 flex-col">
            {/* Collapsible Inference Settings */}
            {settingsOpen && (
              <div className="border-b border-[#263248] bg-[#111827] px-6 py-4">
                <div className="mx-auto grid max-w-4xl grid-cols-1 gap-6 sm:grid-cols-3">
                  <label className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-300">max_length</span>
                      <span className="font-mono text-slate-400 tabular-nums">
                        {settings.maxLength}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={256}
                      max={8192}
                      step={128}
                      value={settings.maxLength}
                      onChange={(e) =>
                        setSettings((s) => ({ ...s, maxLength: Number(e.target.value) }))
                      }
                      className="w-full accent-blue-500"
                    />
                  </label>

                  <label className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-300">temperature</span>
                      <span className="font-mono text-slate-400 tabular-nums">
                        {settings.temperature.toFixed(2)}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0}
                      max={1.5}
                      step={0.05}
                      value={settings.temperature}
                      onChange={(e) =>
                        setSettings((s) => ({ ...s, temperature: Number(e.target.value) }))
                      }
                      className="w-full accent-blue-500"
                    />
                  </label>

                  <label className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-300">top_p</span>
                      <span className="font-mono text-slate-400 tabular-nums">
                        {settings.topP.toFixed(2)}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0.1}
                      max={1.0}
                      step={0.05}
                      value={settings.topP}
                      onChange={(e) =>
                        setSettings((s) => ({ ...s, topP: Number(e.target.value) }))
                      }
                      className="w-full accent-blue-500"
                    />
                  </label>
                </div>
              </div>
            )}

            {/* Chat Message Feed */}
            <div className="flex-1 overflow-y-auto px-6 py-6">
              <div className="mx-auto max-w-4xl space-y-5">
                {activeChat && activeChat.messages.length === 0 && !isGenerating ? (
                  <div className="py-16 text-center space-y-6">
                    <div className="space-y-2">
                      <h2 className="text-2xl font-semibold text-white">
                        Offline AI Coding Workspace
                      </h2>
                      <p className="mx-auto max-w-lg text-sm text-slate-400">
                        Test local Markdown/code rendering here, inspect live Hugging Face ONNX file trees in Model Manager, or download the complete Windows Python desktop bundle.
                      </p>
                    </div>

                    <div className="mx-auto grid max-w-2xl grid-cols-1 gap-2.5 text-left">
                      {STARTER_PROMPTS.map((sample) => (
                        <button
                          key={sample}
                          type="button"
                          disabled={!loadedModelName}
                          onClick={() => sendPrompt(sample)}
                          className="rounded-lg border border-[#263248] bg-[#111827] px-4 py-3 text-sm text-slate-300 transition-colors hover:border-blue-500/50 hover:bg-[#161F33] disabled:opacity-40 cursor-pointer"
                        >
                          {sample}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <>
                    {activeChat?.messages.map((msg) =>
                      msg.role === 'user' ? (
                        <div key={msg.id} className="flex justify-end">
                          <div className="max-w-[80%] rounded-xl bg-blue-600 px-4 py-3 text-sm leading-relaxed text-white">
                            {msg.content}
                          </div>
                        </div>
                      ) : (
                        <div
                          key={msg.id}
                          className="rounded-xl border border-[#263248] bg-[#111827] p-5"
                        >
                          <MarkdownMessage content={msg.content} />
                        </div>
                      )
                    )}

                    {isGenerating && (
                      <div className="rounded-xl border border-[#263248] bg-[#111827] p-5">
                        <MarkdownMessage
                          content={streamingContent || 'Generating tokens locally...'}
                        />
                      </div>
                    )}
                  </>
                )}
                <div ref={messagesEndRef} />
              </div>
            </div>

            {/* Bottom Prompt Composer */}
            <div className="shrink-0 border-t border-[#263248] bg-[#0B1120] px-6 py-4">
              <div className="mx-auto max-w-4xl">
                {!loadedModelName && (
                  <div className="mb-2.5 flex items-center justify-between rounded-lg border border-amber-500/30 bg-amber-950/20 px-3.5 py-2 text-xs text-amber-300">
                    <span>No local model is loaded in memory. Load a ready model above or download one in Model Manager.</span>
                    <button
                      type="button"
                      onClick={() => setActiveView('models')}
                      className="font-semibold text-amber-200 underline cursor-pointer"
                    >
                      Open Model Manager
                    </button>
                  </div>
                )}

                <div className="flex items-end gap-3 rounded-xl border border-[#263248] bg-[#111827] p-3 focus-within:border-blue-500/70">
                  <textarea
                    rows={2}
                    value={promptInput}
                    onChange={(e) => setPromptInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        sendPrompt();
                      }
                    }}
                    placeholder={
                      loadedModelName
                        ? `Message ${loadedModelName} (Enter to send, Shift+Enter for newline)...`
                        : 'Load a local ONNX model to start chatting...'
                    }
                    className="max-h-40 flex-1 resize-none bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
                  />

                  <div className="flex items-center gap-2 shrink-0">
                    {isGenerating ? (
                      <button
                        type="button"
                        onClick={handleStopGenerating}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-rose-500 whitespace-nowrap cursor-pointer"
                      >
                        <Square className="h-3.5 w-3.5 fill-current" />
                        <span>Stop Generating</span>
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={!promptInput.trim() || !loadedModelName}
                        onClick={() => sendPrompt()}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap cursor-pointer"
                      >
                        <Send className="h-3.5 w-3.5" />
                        <span>Send</span>
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
