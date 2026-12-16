import requirementsTxt from '../../offline_coder/requirements.txt?raw';
import dbPy from '../../offline_coder/db.py?raw';
import hfDownloaderPy from '../../offline_coder/hf_downloader.py?raw';
import onnxEnginePy from '../../offline_coder/onnx_llm_engine.py?raw';
import appPy from '../../offline_coder/app.py?raw';
import readmeMd from '../../offline_coder/README.md?raw';
import { PresetModel } from '../types';

export interface DeliverableFile {
  filename: string;
  zipPath: string;
  language: string;
  role: string;
  content: string;
}

export const DELIVERABLE_FILES: DeliverableFile[] = [
  {
    filename: 'app.py',
    zipPath: 'offline_coder/app.py',
    language: 'python',
    role: 'CustomTkinter desktop UI, chat view, Markdown/Copy Code renderer, and Model Manager',
    content: appPy,
  },
  {
    filename: 'hf_downloader.py',
    zipPath: 'offline_coder/hf_downloader.py',
    language: 'python',
    role: 'Hugging Face tree API crawler and .part + HTTP Range resumable downloader',
    content: hfDownloaderPy,
  },
  {
    filename: 'onnx_llm_engine.py',
    zipPath: 'offline_coder/onnx_llm_engine.py',
    language: 'python',
    role: '100% offline onnxruntime-genai loader, background token streamer, and RAM unloader',
    content: onnxEnginePy,
  },
  {
    filename: 'db.py',
    zipPath: 'offline_coder/db.py',
    language: 'python',
    role: 'Thread-safe SQLite storage for chats, messages, and inference settings',
    content: dbPy,
  },
  {
    filename: 'requirements.txt',
    zipPath: 'offline_coder/requirements.txt',
    language: 'text',
    role: 'Python package dependencies for Windows',
    content: requirementsTxt,
  },
  {
    filename: 'README.md',
    zipPath: 'offline_coder/README.md',
    language: 'markdown',
    role: 'Windows installation, GPU acceleration options, and run instructions',
    content: readmeMd,
  },
];

export const PRESET_MODELS: PresetModel[] = [
  {
    modelName: 'phi-4-mini-instruct-onnx-int4',
    displayName: 'Phi-4-mini-instruct (ONNX int4 CPU)',
    repoId: 'microsoft/Phi-4-mini-instruct-onnx',
    revision: 'main',
    subfolder: 'cpu_and_mobile/cpu-int4-rtn-block-32-acc-level-4',
    quantization: 'INT4 RTN Block-32',
    approxSize: '~2.5 GB',
    description: 'Official Microsoft Phi-4-mini quantized for fast CPU coding & reasoning.',
  },
  {
    modelName: 'qwen2.5-coder-3b-instruct-onnx-int4',
    displayName: 'Qwen2.5-Coder-3B-Instruct (ONNX int4)',
    repoId: '9thLevelSoftware/qwen2.5-coder-3b-instruct-onnx-genai-int4',
    revision: 'main',
    subfolder: '',
    quantization: 'INT4 GenAI',
    approxSize: '~2.1 GB',
    description: 'Dedicated code-generation & refactoring model tuned for multi-language coding.',
  },
  {
    modelName: 'deepseek-r1-distill-qwen-7b-onnx-int4',
    displayName: 'DeepSeek-R1-Distill-Qwen-7B (ONNX int4)',
    repoId: 'keisuke-miyako/DeepSeek-R1-Distill-Qwen-7B-onnx-int4',
    revision: 'main',
    subfolder: '',
    quantization: 'INT4 GenAI',
    approxSize: '~4.6 GB',
    description: 'Step-by-step reasoning and complex algorithm synthesis (16 GB+ RAM recommended).',
  },
  {
    modelName: 'qwen2.5-1.5b-instruct-onnx-int4',
    displayName: 'Qwen2.5-1.5B-Instruct (ONNX int4)',
    repoId: 'keisuke-miyako/Qwen2.5-1.5B-Instruct-onnx-int4',
    revision: 'main',
    subfolder: '',
    quantization: 'INT4 GenAI',
    approxSize: '~1.2 GB',
    description: 'Ultra-lightweight model for rapid local snippets on laptops with 8 GB RAM.',
  },
];
