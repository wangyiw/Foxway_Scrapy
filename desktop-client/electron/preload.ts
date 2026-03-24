import { contextBridge, ipcRenderer } from 'electron';

// 暴露安全的API给渲染进程
contextBridge.exposeInMainWorld('electronAPI', {
  // 保存文件对话框
  saveFile: (defaultPath: string) => ipcRenderer.invoke('dialog:saveFile', defaultPath),
  
  // 下载文件
  downloadFile: (url: string, savePath: string) => 
    ipcRenderer.invoke('download:file', url, savePath),
  
  // 在文件夹中显示文件
  showInFolder: (filePath: string) => 
    ipcRenderer.invoke('file:showInFolder', filePath),
});

// TypeScript类型定义
export interface ElectronAPI {
  saveFile: (defaultPath: string) => Promise<string | null>;
  downloadFile: (url: string, savePath: string) => Promise<{ success: boolean; path?: string; error?: string }>;
  showInFolder: (filePath: string) => Promise<void>;
}

declare global {
  interface Window {
    electronAPI: ElectronAPI;
  }
}
