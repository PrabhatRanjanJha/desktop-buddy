import { useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import type { ThreeEvent } from '@react-three/fiber'
import type { Mesh } from 'three'
import { usePetState } from './hooks/usePetState'

function PlaceholderPet({ active }: { active: boolean }) {
  const ref = useRef<Mesh>(null)

  useFrame((_, delta) => {
    // Sleepy slow spin when inactive, lively when active.
    if (ref.current) ref.current.rotation.y += delta * (active ? 1 : 0.25)
  })

  const startDrag = (e: ThreeEvent<PointerEvent>) => {
    if (e.nativeEvent.button !== 0) return
    window.pet?.dragStart()

    const end = () => {
      window.pet?.dragEnd()
      window.removeEventListener('pointerup', end)
      window.removeEventListener('pointercancel', end)
      window.removeEventListener('blur', end)
    }
    window.addEventListener('pointerup', end)
    window.addEventListener('pointercancel', end)
    window.addEventListener('blur', end)
  }

  return (
    <mesh
      ref={ref}
      onPointerOver={() => {
        document.body.style.cursor = 'grab'
        window.pet?.setInteractive(true)
      }}
      onPointerOut={() => {
        document.body.style.cursor = 'default'
        window.pet?.setInteractive(false)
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

  return (
    <div className="pet-root">
      <div className={`status ${active ? 'status-active' : ''}`}>
        <span className="status-dot" />
        {active ? 'Active' : 'Inactive'}
      </div>
      <Canvas camera={{ position: [0, 0, 4], fov: 45 }}>
        <ambientLight intensity={0.8} />
        <directionalLight position={[3, 4, 5]} intensity={1.5} />
        <PlaceholderPet active={active} />
      </Canvas>
    </div>
  )
}