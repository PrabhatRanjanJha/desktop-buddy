export {}

declare global {
  interface Window {
    pet?: {
      setInteractive: (value: boolean) => void
      dragStart: () => void
      dragEnd: () => void
      focus: () => void
      getState: () => Promise<'inactive' | 'active' | null>
      onState: (callback: (state: 'inactive' | 'active') => void) => () => void
      getBackendInfo: () => Promise<{ url: string; token: string } | null>
    }
  }
}