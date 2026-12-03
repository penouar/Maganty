import { load, save } from "./storage";

/** Accessibility display preferences (per device): text size and high contrast. Applied on <html>. */
export type TextSize = "normal" | "large" | "xl";
export function getDisplay(): { text: TextSize; contrast: boolean } {
  const t = load("maganty_text");
  return { text: t === "large" || t === "xl" ? t : "normal", contrast: load("maganty_contrast") === "1" };
}
export function applyDisplay(): void {
  const d = getDisplay();
  document.documentElement.dataset.text = d.text;
  if (d.contrast) document.documentElement.dataset.contrast = "high"; else delete document.documentElement.dataset.contrast;
}
export function setDisplay(p: Partial<{ text: TextSize; contrast: boolean }>): void {
  if (p.text) save("maganty_text", p.text);
  if (p.contrast !== undefined) save("maganty_contrast", p.contrast ? "1" : "0");
  applyDisplay();
}

/** Caregiver quiet hours ("HH:MM", may wrap past midnight). Only NON-emergency pop-ups are silenced. */
export function inQuietHours(start: string | null, end: string | null, now = new Date()): boolean {
  if (!start || !end || start === end) return false;
  const m = (x: string) => Number(x.slice(0, 2)) * 60 + Number(x.slice(3, 5));
  const cur = now.getHours() * 60 + now.getMinutes(), a = m(start), b = m(end);
  return a < b ? cur >= a && cur < b : cur >= a || cur < b;
}
