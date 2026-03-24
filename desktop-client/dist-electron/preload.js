"use strict";
const electron = require("electron");
electron.contextBridge.exposeInMainWorld("electronAPI", {
  // 保存文件对话框
  saveFile: (defaultPath) => electron.ipcRenderer.invoke("dialog:saveFile", defaultPath),
  // 下载文件
  downloadFile: (url, savePath) => electron.ipcRenderer.invoke("download:file", url, savePath),
  // 在文件夹中显示文件
  showInFolder: (filePath) => electron.ipcRenderer.invoke("file:showInFolder", filePath)
});
