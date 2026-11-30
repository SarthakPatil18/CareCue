export type DeskSection = 'caregivers' | 'patients'

export type DeskLocation = {
  section: DeskSection
  caregiverId: string | null
  patientId: string | null
}

export function readDesk(): DeskLocation {
  const params = new URLSearchParams(window.location.search)
  return {
    section: params.get('section') === 'caregivers' ? 'caregivers' : 'patients',
    caregiverId: params.get('caregiver'),
    patientId: params.get('patient'),
  }
}

export function writeDesk(location: DeskLocation, mode: 'push' | 'replace' = 'push'): void {
  const params = new URLSearchParams()
  params.set('section', location.section)
  if (location.caregiverId) params.set('caregiver', location.caregiverId)
  if (location.patientId) params.set('patient', location.patientId)
  const next = `/app?${params.toString()}`
  const current = `${window.location.pathname}${window.location.search}`
  if (current === next) return
  if (mode === 'replace') window.history.replaceState({}, '', next)
  else window.history.pushState({}, '', next)
}
