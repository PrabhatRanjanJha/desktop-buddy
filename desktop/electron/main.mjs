import { app, BrowserWindow, ipcMain, screen } from 'electron';
import path from 'node:path'
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const DEV_URL = 'http://127.0.0.1:5173'
const isDev = !app.isPackaged

let petWindow = null
let dragTimer = null
let wantInteractive = false

function createPetWindow() {
    const { workArea } = screen.getPrimaryDisplay()
    const width = 320
    const height = 360

    petWindow = new BrowserWindow({
        width,
        height,
        x: workArea.x + workArea.width - width,
        y: workArea.y + workArea.height - height,

        transparent: true,
        frame: false,
        resizable: false,
        hasShadow: false,
        alwaysOnTop: true,
        skipTaskbar: true,

        webPreferences: {
            preload: path.join(__dirname, 'preload.cjs'),
            contextIsolation: true,
            nodeIntegration: false,
            sandbox: true
        }
    })

    petWindow.setAlwaysOnTop(true, 'floating')
    applyInteractivity()
    petWindow.on('closed', () => {
        stopDrag()
        petWindow = null
    })

    if (isDev) {petWindow.loadURL(DEV_URL)}
    else {petWindow.loadURL(path.join(__dirname, '../dist/index.html'))}
}

function applyInteractivity() {
    if (!petWindow) return

    if (wantInteractive || dragTimer) {
        petWindow.setIgnoreMouseEvents(false)
    } else {
        petWindow.setIgnoreMouseEvents(true, {forward:true})
    }
}

function stopDrag() {
    if (dragTimer) {
        clearInterval(dragTimer)
        dragTimer = null
    }
    applyInteractivity()
}


function isFromPetWindow(event) {
    return petWindow !== null && event.sender === petWindow.webContents
}


ipcMain.on('pet:set-interactive', (event, value)=>{
    if (!isFromPetWindow(event) || typeof value !== 'boolean') return
    wantInteractive = value
    applyInteractivity()
})

ipcMain.on('pet:drag-start', (event)=>{
    if (!isFromPetWindow(event) || dragTimer) return
    
    const startCursor = screen.getCursorScreenPoint()
    const startBounds = petWindow.getBounds()

    dragTimer = setInterval(()=>{
        if (!petWindow) return stopDrag
        const cursor = screen.getCursorScreenPoint()

        petWindow.setBounds({
            x: Math.round(startBounds.x + cursor.x - startCursor.x),
            y: Math.round(startBounds.y + cursor.y - startCursor.y),
            width: startBounds.width,
            height: startBounds.height
        })
    }, 8)

    applyInteractivity()
})

ipcMain.on('pet:drag-end', (event)=>{
    if (isFromPetWindow(event)) stopDrag()
})


app.whenReady().then(createPetWindow)
app.on('window-all-closed', ()=>app.quit())