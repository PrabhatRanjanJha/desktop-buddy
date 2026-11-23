// Tracks every UI element currently under the cursor that needs real clicks.
const hovered = new Set<string>()

export function setHover(source: string, hovering: boolean) {
  if (hovering) hovered.add(source)
  else hovered.delete(source)
  // The window accepts clicks while *any* source is hovered.
  window.pet?.setInteractive(hovered.size > 0)
}