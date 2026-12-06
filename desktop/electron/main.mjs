import {
    app,
    BrowserWindow,
    globalShortcut,
    ipcMain,
    Menu,
    nativeImage,
    screen,
    Tray,
  } from 'electron'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import fs from 'node:fs'
  
const __dirname = path.dirname(fileURLToPath(import.meta.url))
const DEV_URL = 'http://127.0.0.1:5173'
const isDev = !app.isPackaged
const TOGGLE_SHORTCUT = 'Control+Alt+Space'

const BACKEND_PORT = 8765
const BACKEND_DIR = path.join(__dirname, '../../backend')
const BACKEND_PYTHON = path.join(BACKEND_DIR, '.venv', 'Scripts', 'python.exe')
const backendToken = randomBytes(32).toString('hex') // new on every launch
let backendProcess = null
let backendRestartCount = 0
let backendRestartTimer = null
let appQuitting = false

let petWindow = null
let tray = null // keep a reference, or the tray icon can disappear (garbage collection)
let dragTimer = null
let wantInteractive = false
let power = 'inactive' // 'inactive' | 'active'

// ---------- Power state ----------

function setPower(next) {
  if (next === power) return
  power = next

  if (petWindow && !petWindow.isDestroyed()) {
    petWindow.webContents.send('pet:state', power)
  }
  updateTray()
}

function togglePower() {
  setPower(power === 'active' ? 'inactive' : 'active')
}

// ---------- Tray ----------

// Draws a filled circle as a raw BGRA bitmap, so no image file is needed.
function makeTrayIcon(active) {
  const size = 32
  const buf = Buffer.alloc(size * size * 4)
  const [r, g, b] = active ? [255, 138, 61] : [140, 140, 140]

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = x - 15.5
      const dy = y - 15.5
      if (dx * dx + dy * dy <= 13 * 13) {
        const i = (y * size + x) * 4
        buf[i] = b
        buf[i + 1] = g
        buf[i + 2] = r
        buf[i + 3] = 255
      }
    }
  }
  // scaleFactor 2 means "32 pixels drawn for a 16-unit icon" (sharp on HiDPI).
  return nativeImage.createFromBitmap(buf, { width: size, height: size, scaleFactor: 2 })
}

function updateTray() {
  if (!tray) return
  const active = power === 'active'
  tray.setImage(makeTrayIcon(active))
  tray.setToolTip(`Desktop Buddy (${active ? 'active' : 'inactive'})`)
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: active ? 'Deactivate' : 'Activate', click: togglePower },
      { type: 'separator' },
      { label: 'Quit', click: () => app.quit() },
    ]),
  )
}

function createTray() {
  tray = new Tray(makeTrayIcon(false))
  tray.on('click', togglePower) // left-click toggles, right-click opens the menu
  updateTray()
}

// ---------- Window ----------

function createPetWindow() {
  const { workArea } = screen.getPrimaryDisplay()
  const width = 360
  const height = 620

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
      sandbox: true,
    },
  })

  petWindow.setAlwaysOnTop(true, 'floating')
  applyInteractivity()
  petWindow.on('closed', () => {
    stopDrag()
    petWindow = null
  })

  if (isDev) {
    petWindow.loadURL(DEV_URL)
  } else {
    petWindow.loadFile(path.join(__dirname, '../dist/index.html'))
  }
}

function applyInteractivity() {
  if (!petWindow) return
  if (wantInteractive || dragTimer) {
    petWindow.setIgnoreMouseEvents(false)
  } else {
    petWindow.setIgnoreMouseEvents(true, { forward: true })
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

// ---------- IPC ----------

ipcMain.on('pet:set-interactive', (event, value) => {
  if (!isFromPetWindow(event) || typeof value !== 'boolean') return
  wantInteractive = value
  applyInteractivity()
})

ipcMain.on('pet:drag-start', (event) => {
  if (!isFromPetWindow(event) || dragTimer) return

  const startCursor = screen.getCursorScreenPoint()
  const startBounds = petWindow.getBounds()

  dragTimer = setInterval(() => {
    if (!petWindow) return stopDrag()
    const cursor = screen.getCursorScreenPoint()
    petWindow.setBounds({
      x: Math.round(startBounds.x + cursor.x - startCursor.x),
      y: Math.round(startBounds.y + cursor.y - startCursor.y),
      width: startBounds.width,
      height: startBounds.height,
    })
  }, 8)

  applyInteractivity()
})

ipcMain.on('pet:drag-end', (event) => {
  if (isFromPetWindow(event)) stopDrag()
})

ipcMain.on('pet:focus', (event) => {
  if (isFromPetWindow(event)) petWindow.focus()
})

ipcMain.handle('pet:get-state', (event) => {
  return isFromPetWindow(event) ? power : null
})

// ---------- Backend process ----------

function startBackend() {
  if (!fs.existsSync(BACKEND_PYTHON)) {
    console.error(`[backend] Python not found at ${BACKEND_PYTHON}. Create the venv first.`)
    return
  }

  backendProcess = spawn(BACKEND_PYTHON, ['main.py'], {
    cwd: BACKEND_DIR,
    env: {
      ...process.env,
      PYTHONUNBUFFERED: '1', // show Python output immediately
      BUDDY_TOKEN: backendToken,
      BUDDY_PORT: String(BACKEND_PORT),
      BUDDY_ALLOWED_ORIGINS: new URL(DEV_URL).origin,
      BUDDY_EXIT_WHEN_STDIN_CLOSES: '1',
    },
    stdio: ['pipe', 'pipe', 'pipe'], // stdin stays open: that is the watchdog
    windowsHide: true,
  })

  const log = (data) => console.log(`[backend] ${String(data).trimEnd()}`)
  backendProcess.stdout.on('data', log)
  backendProcess.stderr.on('data', log)
  backendProcess.on('error', (err) => console.error('[backend] failed to start:', err))
  backendProcess.on('exit', (code) => {
    console.log(`[backend] exited with code ${code}`)
    backendProcess = null
    if (appQuitting) return
    if (backendRestartCount >= 5) {
      if (petWindow && !petWindow.isDestroyed()) {
        petWindow.webContents.send('pet:backend-status', 'offline')
      }
      console.error('[backend] stopped after 5 restart attempts')
      return
    }
    const delay = Math.min(1000 * 2 ** backendRestartCount, 8000)
    backendRestartCount += 1
    backendRestartTimer = setTimeout(startBackend, delay)
  })
}

function stopBackend() {
  if (backendProcess) {
    backendProcess.kill()
    backendProcess = null
  }
}

ipcMain.handle('backend:get-info', (event) => {
  if (!isFromPetWindow(event)) return null
  return { url: `ws://127.0.0.1:${BACKEND_PORT}/ws`, token: backendToken }
})

// ---------- App lifecycle ----------

app.whenReady().then(() => {
  startBackend()
  createPetWindow()
  createTray()

  const ok = globalShortcut.register(TOGGLE_SHORTCUT, togglePower)
  if (!ok) {
    console.warn(`Could not register ${TOGGLE_SHORTCUT} (another app may own it). Use the tray icon instead.`)
  }
})

app.on('will-quit', () => {
  appQuitting = true
  if (backendRestartTimer) clearTimeout(backendRestartTimer)
  globalShortcut.unregisterAll()
  stopBackend()
})
app.on('window-all-closed', () => app.quit())