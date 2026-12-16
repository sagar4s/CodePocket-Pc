export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  createdAt: string;
}

export interface ChatSession {
  id: string;
  title: string;
  modelName: string;
  messages: ChatMessage[];
  updatedAt: string;
}

export interface InferenceSettings {
  maxLength: number;
  temperature: number;
  topP: number;
}

export interface PresetModel {
  modelName: string;
  displayName: string;
  repoId: string;
  revision: string;
  subfolder: string;
  quantization: string;
  approxSize: string;
  description: string;
}

export interface HfRemoteFile {
  path: string;
  relativePath: string;
  size: number;
}

export interface LocalModelRecord {
  modelName: string;
  repoId: string;
  revision: string;
  subfolder: string;
  totalBytes: number;
  downloadedBytes: number;
  status: 'ready' | 'paused' | 'downloading';
  files: HfRemoteFile[];
}

export interface ActiveDownloadState {
  modelName: string;
  repoId: string;
  revision: string;
  subfolder: string;
  status: 'fetching' | 'downloading' | 'paused' | 'completed' | 'cancelled' | 'error';
  percent: number;
  downloadedBytes: number;
  totalBytes: number;
  currentFile: string;
  filesDone: number;
  filesTotal: number;
  speedMbps: number;
  errorMessage?: string;
}
