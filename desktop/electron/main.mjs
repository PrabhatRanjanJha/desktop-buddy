import { app, BrowserWindow, screen } from 'electron';
import path from 'node:path'
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const DEV_URL = 'http://127.0.0.1:5173'
const isDev = !app.isPackaged

function createPetWindow() {
    const { workArea } = screen.getPrimaryDisplay()
    const width = 320
    const height = 360

    const win = new BrowserWindow({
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
            contextIsolation: true,
            nodeIntegration: false,
            sandbox: true
        }
    })

    win.setAlwaysOnTop(true, 'floating')

    if (isDev) {win.loadURL(DEV_URL)}
    else {win.loadURL(path.join(__dirname, '../dist/index.html'))}
}

app.whenReady().then(createPetWindow)
app.on('window-all-closed', ()=>app.quit())