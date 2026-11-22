import { useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import type { Mesh } from 'three';

function PlaceholderPet() {
  const ref = useRef<Mesh>(null)

  useFrame((_, delta) => {
    if (ref.current) ref.current.rotation.y += delta
  })

  return (
    <mesh ref={ref}>
      <boxGeometry args={[1.2, 1.2, 1.2]} />
      <meshStandardMaterial color = "#ff8a3d"/>
    </mesh>
  )
}

export default function App() {
  return (
    <div className='pet-root'>
      <Canvas camera={{ position: [0, 0, 4], fov: 45}}>
        <ambientLight intensity={0.8}>
          <directionalLight position={[3,4,5]} intensity={1.5} />
          <PlaceholderPet />
        </ambientLight>
      </Canvas>
    </div>
  )
}