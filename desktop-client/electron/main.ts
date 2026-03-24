import { app, BrowserWindow, ipcMain, dialog } from 'electron';
import * as path from 'path';
import * as fs from 'fs';

// 单实例锁：确保只运行一个应用实例
const gotTheLock = app.requestSingleInstanceLock();

if (!gotTheLock) {
  // 如果获取锁失败，说明已经有实例在运行，退出当前实例
  app.quit();
} else {
  // 当第二个实例尝试启动时，聚焦到第一个实例的窗口
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
}

let mainWindow: BrowserWindow | null = null;

const createWindow = () => {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 800,
    minHeight: 600,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      nodeIntegration: false,
      contextIsolation: true,
    },
    title: 'Foxway 手机价格爬虫',
    autoHideMenuBar: true,
    show: false, // 先不显示，等加载完成后再显示
  });

  // 等待页面加载完成后再显示窗口
  mainWindow.once('ready-to-show', () => {
    mainWindow?.show();
  });

  // 开发模式检测：检查是否打包（__dirname会包含app.asar）
  const isDev = !app.isPackaged;
  
  if (isDev) {
    // 开发模式：加载开发服务器
    mainWindow.loadURL('http://localhost:5173');
    mainWindow.webContents.openDevTools();
  } else {
    // 生产模式：加载打包后的文件
    mainWindow.loadFile(path.join(__dirname, '../dist/index.html'));
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
};

app.whenReady().then(() => {
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

// IPC处理：保存文件对话框
ipcMain.handle('dialog:saveFile', async (_event, defaultPath: string) => {
  if (!mainWindow) return null;
  
  const result = await dialog.showSaveDialog(mainWindow, {
    defaultPath,
    filters: [
      { name: 'Excel Files', extensions: ['xlsx'] },
      { name: 'All Files', extensions: ['*'] }
    ]
  });
  
  return result.filePath;
});

// IPC处理：下载文件
ipcMain.handle('download:file', async (_event, url: string, savePath: string) => {
  try {
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const buffer = await response.arrayBuffer();
    fs.writeFileSync(savePath, Buffer.from(buffer));
    
    return { success: true, path: savePath };
  } catch (error) {
    console.error('Download error:', error);
    return { success: false, error: String(error) };
  }
});

// IPC处理：打开文件所在文件夹
ipcMain.handle('file:showInFolder', async (_event, filePath: string) => {
  const { shell } = require('electron');
  shell.showItemInFolder(filePath);
});
