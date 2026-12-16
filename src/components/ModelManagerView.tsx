import { useState } from 'react';
import {
  Download,
  FolderOpen,
  Pause,
  Play,
  RefreshCw,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { PRESET_MODELS } from '../data/deliverables';
import {
  ActiveDownloadState,
  HfRemoteFile,
  LocalModelRecord,
  PresetModel,
} from '../types';

interface ModelManagerViewProps {
  activeDownload: ActiveDownloadState | null;
  localModels: LocalModelRecord[];
  loadedModelName: string;
  onStartDownload: (
    modelName: string,
    repoId: string,
    revision: string,
    subfolder: string,
    prefetchedFiles?: HfRemoteFile[]
  ) => void;
  onPauseDownload: () => void;
  onResumeDownload: () => void;
  onCancelDownload: () => void;
  onLoadModelInChat: (modelName: string) => void;
  onDeleteModel: (modelName: string) => void;
}

function formatMB(bytes: number): string {
  return (bytes / (1024 * 1024)).toFixed(1);
}

async function fetchHfTree(
  repoId: string,
  revision: string,
  subfolder: string
): Promise<HfRemoteFile[]> {
  const cleanRepo = repoId.trim().replace(/^\/+|\/+$/g, '');
  const cleanRev = revision.trim() || 'main';
  const cleanSub = subfolder.trim().replace(/^\/+|\/+$/g, '');

  if (!cleanRepo.includes('/')) {
    throw new Error('Repository ID must be in "owner/repo-name" format.');
  }

  const queue: string[] = [cleanSub];
  const collected: HfRemoteFile[] = [];

  while (queue.length > 0) {
    const dir = queue.shift()!;
    const encodedRev = encodeURIComponent(cleanRev);
    const encodedDir = dir
      ? '/' +
        dir
          .split('/')
          .filter(Boolean)
          .map((s) => encodeURIComponent(s))
          .join('/')
      : '';
    const url = `https://huggingface.co/api/models/${cleanRepo}/tree/${encodedRev}${encodedDir}`;

    const res = await fetch(url);
    if (!res.ok) {
      throw new Error(`Hugging Face API returned ${res.status} for ${cleanRepo}`);
    }
    const entries: Array<{
      type: string;
      path: string;
      size?: number;
      lfs?: { size?: number };
    }> = await res.json();

    for (const entry of entries) {
      if (entry.type === 'directory') {
        queue.push(entry.path);
      } else if (entry.type === 'file') {
        if (
          entry.path.toLowerCase().endsWith('.md') ||
          entry.path.toLowerCase().endsWith('.gitattributes')
        ) {
          continue;
        }
        const size = Number(entry.lfs?.size ?? entry.size ?? 0);
        const rel =
          cleanSub && entry.path.startsWith(cleanSub + '/')
            ? entry.path.slice(cleanSub.length + 1)
            : entry.path;
        collected.push({
          path: entry.path,
          relativePath: rel,
          size,
        });
      }
    }
  }

  return collected.sort((a, b) => a.relativePath.localeCompare(b.relativePath));
}

export function ModelManagerView({
  activeDownload,
  localModels,
  loadedModelName,
  onStartDownload,
  onPauseDownload,
  onResumeDownload,
  onCancelDownload,
  onLoadModelInChat,
  onDeleteModel,
}: ModelManagerViewProps) {
  const [customRepo, setCustomRepo] = useState('');
  const [customSubfolder, setCustomSubfolder] = useState('');
  const [customRevision, setCustomRevision] = useState('main');

  const [inspectedTarget, setInspectedTarget] = useState<string | null>(null);
  const [inspectedFiles, setInspectedFiles] = useState<HfRemoteFile[]>([]);
  const [inspectLoading, setInspectLoading] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);

  const handleInspect = async (
    label: string,
    repoId: string,
    revision: string,
    subfolder: string
  ) => {
    setInspectedTarget(label);
    setInspectLoading(true);
    setInspectError(null);
    setInspectedFiles([]);

    try {
      const files = await fetchHfTree(repoId, revision, subfolder);
      setInspectedFiles(files);
    } catch (err) {
      setInspectError(
        err instanceof Error ? err.message : 'Unable to reach Hugging Face API.'
      );
    } finally {
      setInspectLoading(false);
    }
  };

  const handlePresetDownload = async (preset: PresetModel) => {
    let files: HfRemoteFile[] | undefined;
    try {
      files = await fetchHfTree(preset.repoId, preset.revision, preset.subfolder);
    } catch {
      // Fall back to estimated sizes if offline or CORS restricted in sandbox
      files = undefined;
    }
    onStartDownload(
      preset.modelName,
      preset.repoId,
      preset.revision,
      preset.subfolder,
      files
    );
  };

  const handleCustomDownload = async () => {
    const repo = customRepo.trim();
    if (!repo) return;
    const sub = customSubfolder.trim();
    const rev = customRevision.trim() || 'main';
    const baseName = repo.split('/').pop() || 'custom-onnx';
    const modelName = sub ? `${baseName}-${sub.split('/').pop()}` : baseName;

    let files: HfRemoteFile[] | undefined;
    try {
      files = await fetchHfTree(repo, rev, sub);
    } catch {
      files = undefined;
    }
    onStartDownload(modelName, repo, rev, sub, files);
  };

  const dlPercent = activeDownload ? Math.min(100, Math.max(0, activeDownload.percent)) : 0;

  return (
    <div className="flex-1 overflow-y-auto px-6 py-6">
      <div className="mx-auto max-w-5xl space-y-8">
        {/* Header & Storage Path */}
        <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-[#263248] pb-4">
          <div>
            <h2 className="text-xl font-semibold text-white">Model Manager & Downloader</h2>
            <p className="mt-1 text-sm text-slate-400">
              Resumable Hugging Face ONNX GenAI downloads using <code className="font-mono text-slate-300">.part</code> staging and HTTP Range headers.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-400 font-mono">
            <FolderOpen className="h-4 w-4 text-slate-500 shrink-0" />
            <span>%LOCALAPPDATA%\OfflineCoder\models\</span>
          </div>
        </div>

        {/* Active Download Card */}
        <section className="rounded-xl border border-[#263248] bg-[#111827] p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-3 text-sm font-semibold text-white">
                {activeDownload ? (
                  <>
                    <span className="truncate">{activeDownload.modelName}</span>
                    <span aria-hidden="true" className="text-slate-600">·</span>
                    <span
                      className={
                        activeDownload.status === 'completed'
                          ? 'text-emerald-400'
                          : activeDownload.status === 'paused'
                          ? 'text-amber-400'
                          : activeDownload.status === 'error' ||
                            activeDownload.status === 'cancelled'
                          ? 'text-rose-400'
                          : 'text-blue-400'
                      }
                    >
                      {activeDownload.status.charAt(0).toUpperCase() +
                        activeDownload.status.slice(1)}
                    </span>
                  </>
                ) : (
                  <span className="text-slate-300">No active download</span>
                )}
              </div>

              <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-400 font-mono tabular-nums">
                {activeDownload ? (
                  <>
                    <span>{dlPercent.toFixed(1)}%</span>
                    <span aria-hidden="true">·</span>
                    <span>
                      {formatMB(activeDownload.downloadedBytes)} /{' '}
                      {formatMB(activeDownload.totalBytes)} MB
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>
                      File {activeDownload.filesDone}/{activeDownload.filesTotal}:{' '}
                      {activeDownload.currentFile || 'Waiting...'}
                    </span>
                    {activeDownload.speedMbps > 0 && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span>{activeDownload.speedMbps.toFixed(1)} MB/s</span>
                      </>
                    )}
                  </>
                ) : (
                  <span className="font-sans">
                    Select a preset ONNX model or enter a custom Hugging Face repository below.
                  </span>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                disabled={!activeDownload || activeDownload.status !== 'downloading'}
                onClick={onPauseDownload}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#263248] bg-[#161F33] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-[#1E293B] disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap shrink-0 cursor-pointer"
              >
                <Pause className="h-3.5 w-3.5" />
                <span>Pause</span>
              </button>
              <button
                type="button"
                disabled={!activeDownload || activeDownload.status !== 'paused'}
                onClick={onResumeDownload}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap shrink-0 cursor-pointer"
              >
                <Play className="h-3.5 w-3.5" />
                <span>Resume</span>
              </button>
              <button
                type="button"
                disabled={
                  !activeDownload ||
                  (activeDownload.status !== 'downloading' &&
                    activeDownload.status !== 'paused')
                }
                onClick={onCancelDownload}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600/90 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-rose-600 disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap shrink-0 cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
                <span>Cancel</span>
              </button>
            </div>
          </div>

          <div className="mt-4 h-2.5 w-full overflow-hidden rounded-full bg-[#1E293B]">
            <div
              className="h-full bg-blue-500 transition-[width] duration-150"
              style={{ width: `${dlPercent}%` }}
            />
          </div>
        </section>

        {/* Preset Models */}
        <section className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-200">
            Preset INT4 ONNX Coding Models
          </h3>
          <div className="divide-y divide-[#263248] overflow-hidden rounded-xl border border-[#263248] bg-[#111827]">
            {PRESET_MODELS.map((preset) => (
              <div
                key={preset.modelName}
                className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="text-sm font-semibold text-white">
                      {preset.displayName}
                    </span>
                    <span className="text-xs text-slate-400 font-mono tabular-nums">
                      {preset.approxSize} · {preset.quantization}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">{preset.description}</p>
                  <p className="font-mono text-xs text-slate-500 truncate">
                    {preset.repoId}
                    {preset.subfolder ? ` / ${preset.subfolder}` : ''}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() =>
                      handleInspect(
                        preset.displayName,
                        preset.repoId,
                        preset.revision,
                        preset.subfolder
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#263248] bg-[#161F33] px-3 py-2 text-xs font-medium text-slate-200 transition-colors hover:bg-[#1E293B] whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <Search className="h-3.5 w-3.5 text-slate-400" />
                    <span>Inspect Tree</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handlePresetDownload(preset)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-blue-500 whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Download</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Custom Hugging Face Repo */}
        <section className="rounded-xl border border-[#263248] bg-[#111827] p-5 space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Custom Hugging Face ONNX Repository
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Queries{' '}
              <code className="font-mono text-slate-300">
                https://huggingface.co/api/models/&#123;repo_id&#125;/tree/&#123;revision&#125;/&#123;subfolder&#125;
              </code>{' '}
              live.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <input
              type="text"
              value={customRepo}
              onChange={(e) => setCustomRepo(e.target.value)}
              placeholder="repo_id (e.g. microsoft/Phi-4-mini-instruct-onnx)"
              className="rounded-lg border border-[#263248] bg-[#0B1120] px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
            <input
              type="text"
              value={customSubfolder}
              onChange={(e) => setCustomSubfolder(e.target.value)}
              placeholder="subfolder (optional, e.g. cpu_and_mobile/cpu-int4...)"
              className="rounded-lg border border-[#263248] bg-[#0B1120] px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
            <input
              type="text"
              value={customRevision}
              onChange={(e) => setCustomRevision(e.target.value)}
              placeholder="revision (main)"
              className="rounded-lg border border-[#263248] bg-[#0B1120] px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={!customRepo.trim()}
              onClick={() =>
                handleInspect(
                  customRepo.trim(),
                  customRepo,
                  customRevision,
                  customSubfolder
                )
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#263248] bg-[#161F33] px-3.5 py-2 text-xs font-medium text-slate-200 transition-colors hover:bg-[#1E293B] disabled:opacity-40 whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Search className="h-3.5 w-3.5 text-slate-400" />
              <span>Inspect Repo Files</span>
            </button>
            <button
              type="button"
              disabled={!customRepo.trim()}
              onClick={handleCustomDownload}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-blue-500 disabled:opacity-40 whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Download Custom Model</span>
            </button>
          </div>
        </section>

        {/* Live Hugging Face Tree Results */}
        {inspectedTarget && (
          <section className="rounded-xl border border-[#263248] bg-[#111827] overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#263248] px-4 py-3">
              <div className="text-sm font-semibold text-white">
                Hugging Face File Manifest · {inspectedTarget}
              </div>
              <button
                type="button"
                onClick={() => setInspectedTarget(null)}
                className="text-xs text-slate-400 hover:text-white cursor-pointer"
              >
                Close
              </button>
            </div>

            {inspectLoading ? (
              <div className="flex items-center gap-2 p-6 text-sm text-slate-400">
                <RefreshCw className="h-4 w-4 animate-spin" />
                <span>Fetching live file tree from huggingface.co...</span>
              </div>
            ) : inspectError ? (
              <div className="p-5 text-sm text-rose-400">{inspectError}</div>
            ) : inspectedFiles.length === 0 ? (
              <div className="p-5 text-sm text-slate-400">
                No model files found at this repository path.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-[#263248] bg-[#161F33] text-slate-400">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Relative File Path</th>
                      <th className="px-4 py-2.5 font-medium text-right">Size (MB)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#263248]/70 font-mono tabular-nums">
                    {inspectedFiles.map((file) => (
                      <tr key={file.path} className="hover:bg-[#161F33]/60">
                        <td className="px-4 py-2 text-slate-200">{file.relativePath}</td>
                        <td className="px-4 py-2 text-right text-slate-400">
                          {formatMB(file.size)} MB
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {/* Downloaded Local Models */}
        <section className="space-y-3 pb-6">
          <h3 className="text-sm font-semibold text-slate-200">
            Local Storage Models
          </h3>
          {localModels.length === 0 ? (
            <div className="rounded-xl border border-[#263248] bg-[#111827] p-6 text-sm text-slate-400">
              No local models stored yet. Download a preset model above to test loading and inference.
            </div>
          ) : (
            <div className="divide-y divide-[#263248] overflow-hidden rounded-xl border border-[#263248] bg-[#111827]">
              {localModels.map((model) => {
                const isLoaded = loadedModelName === model.modelName;
                return (
                  <div
                    key={model.modelName}
                    className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-white">
                        <span>{model.modelName}</span>
                        <span aria-hidden="true" className="text-slate-600">·</span>
                        <span className="font-mono text-xs font-normal text-slate-400 tabular-nums">
                          {formatMB(model.downloadedBytes)} / {formatMB(model.totalBytes)} MB
                        </span>
                        <span aria-hidden="true" className="text-slate-600">·</span>
                        <span
                          className={`text-xs font-medium ${
                            model.status === 'ready'
                              ? 'text-emerald-400'
                              : 'text-amber-400'
                          }`}
                        >
                          {model.status === 'ready' ? 'Ready' : 'Incomplete (.part)'}
                        </span>
                        {isLoaded && (
                          <>
                            <span aria-hidden="true" className="text-slate-600">·</span>
                            <span className="text-xs font-medium text-blue-400">
                              Loaded in RAM
                            </span>
                          </>
                        )}
                      </div>
                      <p className="font-mono text-xs text-slate-500 truncate">
                        {model.repoId}
                        {model.subfolder ? ` / ${model.subfolder}` : ''}
                      </p>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {model.status === 'ready' ? (
                        <button
                          type="button"
                          onClick={() => onLoadModelInChat(model.modelName)}
                          className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-blue-500 whitespace-nowrap shrink-0 cursor-pointer"
                        >
                          {isLoaded ? 'Open Chat' : 'Load in Chat'}
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            onStartDownload(
                              model.modelName,
                              model.repoId,
                              model.revision,
                              model.subfolder,
                              model.files
                            )
                          }
                          className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-blue-500 whitespace-nowrap shrink-0 cursor-pointer"
                        >
                          Resume
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => onDeleteModel(model.modelName)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#263248] bg-[#161F33] px-3 py-1.5 text-xs font-medium text-rose-400 transition-colors hover:bg-rose-950/40 whitespace-nowrap shrink-0 cursor-pointer"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
