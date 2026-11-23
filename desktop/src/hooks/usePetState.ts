import { useEffect, useState } from 'react'

export type PowerState = 'inactive' | 'active'

export function usePetState(): PowerState {
  const [power, setPower] = useState<PowerState>('inactive')

  useEffect(() => {
    let cancelled = false

    // 1) Get the current state once (the page may load after a change).
    window.pet?.getState().then((state) => {
      if (!cancelled && state) setPower(state)
    })

    // 2) Then follow live changes. The returned function unsubscribes.
    const unsubscribe = window.pet?.onState(setPower)

    return () => {
      cancelled = true
      unsubscribe?.()
    }
  }, [])

  return power
}