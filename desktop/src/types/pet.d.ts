export {}

declare global {
    interface Window {
        pet?: {
            setInteractive: (value: boolean) => void
            dragStart: ()=>void
            dragEnd: ()=>void
        }
    }
}