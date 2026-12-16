import { useState } from 'react';
import { Check, Copy, Download, FileCode2, Terminal } from 'lucide-react';
import { DELIVERABLE_FILES } from '../data/deliverables';
import { buildZipBlob } from '../utils/zipBuilder';

export function DeliverablesView() {
  const [selectedFilename, setSelectedFilename] = useState(DELIVERABLE_FILES[0].filename);
  const [copiedFile, setCopiedFile] = useState<string | null>(null);

  const activeFile =
    DELIVERABLE_FILES.find((f) => f.filename === selectedFilename) || DELIVERABLE_FILES[0];

  const handleCopyFile = async () => {
    try {
      await navigator.clipboard.writeText(activeFile.content);
      setCopiedFile(activeFile.filename);
      window.setTimeout(() => setCopiedFile(null), 1500);
    } catch {
      // Ignore clipboard failures
    }
  };

  const handleDownloadZip = () => {
    const blob = buildZipBlob(
      DELIVERABLE_FILES.map((f) => ({
        path: f.zipPath,
        content: f.content,
      }))
    );
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'offline_coder_windows.zip';
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex-1 overflow-y-auto px-6 py-6">
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#263248] pb-4">
          <div>
            <h2 className="text-xl font-semibold text-white">
              Windows Python Desktop Application
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Complete modular CustomTkinter + SQLite + <code className="font-mono text-slate-300">onnxruntime-genai</code> source bundle ready to run on Windows.
            </p>
          </div>
          <button
            type="button"
            onClick={handleDownloadZip}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-blue-500 whitespace-nowrap shrink-0 cursor-pointer"
          >
            <Download className="h-4 w-4" />
            <span>Download Windows Bundle (.zip)</span>
          </button>
        </div>

        {/* Windows Quickstart */}
        <section className="rounded-xl border border-[#263248] bg-[#111827] p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Terminal className="h-4 w-4 text-blue-400" />
            <span>Windows PowerShell Quickstart</span>
          </div>
          <pre className="mt-3 overflow-x-auto rounded-lg border border-[#263248] bg-[#0B1120] p-4 font-mono text-xs leading-relaxed text-slate-200">
            <code>{`# 1. Extract offline_coder_windows.zip and enter the folder
cd offline_coder

# 2. Create & activate a Python 3.10–3.12 virtual environment
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1

# 3. Install dependencies (CPU out-of-the-box; swap onnxruntime-genai-cuda or -directml for GPU)
pip install --upgrade pip
pip install -r requirements.txt

# 4. Launch the desktop app
python app.py`}</code>
          </pre>
        </section>

        {/* File Tree & Code Viewer */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-[280px_1fr]">
          <div className="rounded-xl border border-[#263248] bg-[#111827] p-2 space-y-1 self-start">
            <div className="px-3 py-2 text-xs font-semibold text-slate-400">
              Deliverable Files ({DELIVERABLE_FILES.length})
            </div>
            {DELIVERABLE_FILES.map((file) => {
              const isSelected = file.filename === activeFile.filename;
              return (
                <button
                  key={file.filename}
                  type="button"
                  onClick={() => setSelectedFilename(file.filename)}
                  className={`w-full rounded-lg px-3 py-2.5 text-left transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-[#1E293B] text-white'
                      : 'text-slate-400 hover:bg-[#161F33] hover:text-slate-200'
                  }`}
                >
                  <div className="flex items-center gap-2 font-mono text-xs font-medium">
                    <FileCode2 className="h-3.5 w-3.5 shrink-0 text-blue-400" />
                    <span className="truncate">{file.filename}</span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] leading-snug text-slate-500">
                    {file.role}
                  </p>
                </button>
              );
            })}
          </div>

          <div className="overflow-hidden rounded-xl border border-[#263248] bg-[#111827]">
            <div className="flex items-center justify-between border-b border-[#263248] bg-[#161F33] px-4 py-3">
              <div className="min-w-0">
                <span className="font-mono text-xs font-semibold text-white">
                  {activeFile.zipPath}
                </span>
                <span className="ml-3 text-xs text-slate-400 font-mono tabular-nums">
                  {activeFile.content.split('\n').length} lines
                </span>
              </div>
              <button
                type="button"
                onClick={handleCopyFile}
                className="inline-flex items-center gap-1.5 rounded-md border border-[#2E3C57] bg-[#1B263B] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-[#25334F] whitespace-nowrap shrink-0 cursor-pointer"
              >
                {copiedFile === activeFile.filename ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5 text-slate-400" />
                    <span>Copy File</span>
                  </>
                )}
              </button>
            </div>
            <pre className="max-h-[600px] overflow-auto bg-[#0B1120] p-4 font-mono text-xs leading-relaxed text-slate-200">
              <code>{activeFile.content}</code>
            </pre>
          </div>
        </section>
      </div>
    </div>
  );
}
