import { useRef, useState } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import type { ThreeEvent } from '@react-three/fiber'
import type { Mesh } from 'three'
import { usePetState } from './hooks/usePetState'
import { useChat } from './hooks/useChat'
import { setHover } from './lib/interactive'
import ChatPanel from './components/Chat/ChatPanel'

const CLICK_MAX_MOVE_PX = 5
const CLICK_MAX_MS = 400

function PlaceholderPet({ active, onClick }: { active: boolean; onClick: () => void }) {
  const ref = useRef<Mesh>(null)

  useFrame((_, delta) => {
    if (ref.current) ref.current.rotation.y += delta * (active ? 1 : 0.25)
  })

  const startDrag = (e: ThreeEvent<PointerEvent>) => {
    if (e.nativeEvent.button !== 0) return
    const startX = e.nativeEvent.screenX
    const startY = e.nativeEvent.screenY
    const startTime = performance.now()

    window.pet?.dragStart()

    const cleanup = () => {
      window.pet?.dragEnd()
      window.removeEventListener('pointerup', onUp)
      window.removeEventListener('pointercancel', cleanup)
      window.removeEventListener('blur', cleanup)
    }

    const onUp = (ev: PointerEvent) => {
      const moved = Math.hypot(ev.screenX - startX, ev.screenY - startY)
      const quick = performance.now() - startTime < CLICK_MAX_MS
      cleanup()
      if (moved < CLICK_MAX_MOVE_PX && quick) onClick()
    }

    window.addEventListener('pointerup', onUp)
    window.addEventListener('pointercancel', cleanup)
    window.addEventListener('blur', cleanup)
  }

  return (
    <mesh
      ref={ref}
      onPointerOver={() => {
        document.body.style.cursor = 'grab'
        setHover('pet', true)
      }}
      onPointerOut={() => {
        document.body.style.cursor = 'default'
        setHover('pet', false)
      }}
      onPointerDown={startDrag}
    >
      <boxGeometry args={[1.2, 1.2, 1.2]} />
      <meshStandardMaterial color={active ? '#ff8a3d' : '#8a8a8a'} />
    </mesh>
  )
}

export default function App() {
  const power = usePetState()
  const active = power === 'active'
  const [chatOpen, setChatOpen] = useState(false)
  const { timeline, send, stop, busy, stopping, status, agentState, approval, respondApproval } = useChat()

  return (
    <div className="pet-root">
      {chatOpen && (
        <ChatPanel
          timeline={timeline}
          status={status}
          busy={busy}
          stopping={stopping}
          agentState={agentState}
          approval={approval}
          onApproval={respondApproval}
          onSend={send}
          onStop={stop}
          onClose={() => setChatOpen(false)}
        />
      )}

      <div className="pet-stage">
        <div className={`status ${active ? 'status-active' : ''}`}>
          <span className="status-dot" />
          {active ? 'Active' : 'Inactive'}
        </div>
        <Canvas camera={{ position: [0, 0, 4], fov: 45 }}>
          <ambientLight intensity={0.8} />
          <directionalLight position={[3, 4, 5]} intensity={1.5} />
          <PlaceholderPet active={active} onClick={() => setChatOpen((o) => !o)} />
        </Canvas>
      </div>
    </div>
  )
}