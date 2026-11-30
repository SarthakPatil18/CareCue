const KEY = 'saathnote.session.v1'

export type SessionLanguage = 'en' | 'hi' | 'mr'

export type SessionSection = 'caregivers' | 'patients'

export type SessionState = {
  caregiverId: string | null
  patientId: string | null
  section: SessionSection
  draftId: string | null
  unsentTranscript: string
  language: SessionLanguage
}

const EMPTY: SessionState = {
  caregiverId: null,
  patientId: null,
  section: 'patients',
  draftId: null,
  unsentTranscript: '',
  language: 'en',
}

function isLanguage(value: unknown): value is SessionLanguage {
  return value === 'en' || value === 'hi' || value === 'mr'
}

export function readSession(): SessionState {
  try {
    const raw = sessionStorage.getItem(KEY)
    if (!raw) return EMPTY
    const parsed = JSON.parse(raw) as Partial<SessionState>
    return {
      caregiverId: typeof parsed.caregiverId === 'string' ? parsed.caregiverId : null,
      patientId: typeof parsed.patientId === 'string' ? parsed.patientId : null,
      section: parsed.section === 'caregivers' ? 'caregivers' : 'patients',
      draftId: typeof parsed.draftId === 'string' ? parsed.draftId : null,
      unsentTranscript: typeof parsed.unsentTranscript === 'string' ? parsed.unsentTranscript : '',
      language: isLanguage(parsed.language) ? parsed.language : 'en',
    }
  } catch {
    return EMPTY
  }
}

export function writeSession(state: SessionState): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    // Private mode can reject storage. The handover still lives on the server for this tab.
  }
}
