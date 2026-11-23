const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('pet', {
    setInteractive: (value) => ipcRenderer.send('pet:set-interactive', Boolean(value)),
    dragStart: () => ipcRenderer.send('pet:drag-start'),
    dragEnd: () => ipcRenderer.send('pet:drag-end'),
    focus: () => ipcRenderer.send('pet:focus'), 

    getState: () => ipcRenderer.invoke('pet:get-state'),
    getBackendInfo: () => ipcRenderer.invoke('backend:get-info'),

    onState: (callback) => {
        const handler = (_event, state) => callback(state)
        ipcRenderer.on('pet:state', handler)
        return () => ipcRenderer.removeListener('pet:state', handler)
    }
})