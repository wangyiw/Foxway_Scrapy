// Electron API类型声明
export interface ElectronAPI {
  saveFile: (defaultPath: string) => Promise<string | null>;
  downloadFile: (url: string, savePath: string) => Promise<{ success: boolean; path?: string; error?: string }>;
  showInFolder: (filePath: string) => Promise<void>;
}

declare global {
  interface Window {
    electronAPI?: ElectronAPI;
  }
}

export {};
