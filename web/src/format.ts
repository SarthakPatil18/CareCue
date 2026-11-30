const STATE_LABEL: Record<string, string> = {
  not_recorded: 'Not recorded',
  recorded: 'Recorded',
  explicitly_did_not_happen: 'Did not happen',
  unknown: 'Unknown',
  mixed: 'Mixed',
}

const STATUS_LABEL: Record<string, string> = {
  recorded: 'Recorded',
  explicitly_negative: 'Did not happen',
  not_recorded: 'Not recorded',
  unknown: 'Unknown',
  unsupported: 'Outside this handover',
}

const BLOCKER_LABEL: Record<string, string> = {
  unresolved_ambiguity: 'A detail is still open. Answer it, or say you don’t know. SaathNote will not choose a value.',
  already_confirmed: 'This handover is already saved.',
}

export function stateLabel(state: string): string {
  return STATE_LABEL[state] ?? 'Not recorded'
}

export function informationLabel(status: string): string {
  return STATUS_LABEL[status] ?? 'Outside this handover'
}

export function blockerLabel(code: string): string {
  return BLOCKER_LABEL[code] ?? 'This handover cannot be saved yet.'
}

export function isIndic(text: string): boolean {
  return /[\u0900-\u097F]/.test(text)
}

export function formatWhen(iso: string | null): string {
  if (!iso) return 'Time not recorded'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return 'Time not recorded'
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  }).format(date)
}

export const LANGUAGES = [
  { id: 'en', label: 'English', recognition: 'en-IN' },
  { id: 'hi', label: 'Hindi', recognition: 'hi-IN' },
  { id: 'mr', label: 'Marathi', recognition: 'mr-IN' },
] as const

export type LanguageId = (typeof LANGUAGES)[number]['id']

export function recognitionLang(id: LanguageId): string {
  return LANGUAGES.find((item) => item.id === id)?.recognition ?? 'en-IN'
}
