import { useEffect, useRef, useState } from 'react'
import {
  ApiError,
  appendUtterance,
  askQuestion,
  confirmHandover,
  correctionCandidates,
  createDraft,
  discardDraft,
  getHandover,
  getLatest,
  getSummary,
  listCaregivers,
  listRecipients,
  sendClarification,
  sendCorrection,
  toApiError,
  type Caregiver,
  type CareRecipient,
  type CorrectionCandidate,
  type Handover,
  type QuestionAnswer,
  type Summary,
} from '../api'
import { Facts } from '../components/Facts'
import { HoldToTalk } from '../components/HoldToTalk'
import { TextLink } from '../components/TextLink'
import { readDesk, writeDesk, type DeskSection } from '../desk'
import {
  blockerLabel,
  formatWhen,
  informationLabel,
  isIndic,
  LANGUAGES,
  recognitionLang,
  type LanguageId,
} from '../format'
import { routeOf } from '../nav'
import { readSession, writeSession } from '../session'
import { useVoice, type MicProblem } from '../useVoice'

type Phase = 'ready' | 'review' | 'saved'
type SpeechField = 'transcript' | 'clarification' | 'correction' | 'question'

const CATEGORY_LABEL: Record<string, string> = {
  meals: 'Food / Meals',
  fluids: 'Fluids',
  rest_sleep: 'Rest / Sleep',
  bathroom: 'Bathroom',
  mobility: 'Mobility',
  other: 'Other',
}

export function Dashboard() {
  const stored = useRef(readSession())
  const voice = useVoice()
  const draftRef = useRef<Handover | null>(null)
  const parkedDraftRef = useRef<Handover | null>(null)
  const busyRef = useRef(false)
  const retryRef = useRef<(() => void) | null>(null)
  const transcriptRef = useRef('')
  const clarificationRef = useRef('')
  const correctionRef = useRef('')
  const questionRef = useRef('')
  const caregiverRef = useRef<string | null>(null)
  const recipientRef = useRef<CareRecipient | null>(null)
  const recipientsRef = useRef<CareRecipient[]>([])
  const requestPatientRef = useRef<(patient: CareRecipient, mode?: 'push' | 'replace') => void>(() => {})
  const chainRef = useRef(Promise.resolve())
  const lastPhraseRef = useRef('')
  const patientGenRef = useRef(0)
  const pendingPhrases = useRef(0)
  const freshTimer = useRef<number | null>(null)
  const [persist, setPersist] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<ApiError | null>(null)
  const [actionError, setActionError] = useState<ApiError | null>(null)
  const [summaryRetry, setSummaryRetry] = useState(false)
  const [busy, setBusy] = useState(false)
  const [placing, setPlacing] = useState(false)
  const [caregivers, setCaregivers] = useState<Caregiver[]>([])
  const [recipients, setRecipients] = useState<CareRecipient[]>([])
  const [section, setSection] = useState<DeskSection>(readDesk().section)
  const [caregiverId, setCaregiverId] = useState<string | null>(stored.current.caregiverId)
  const [recipient, setRecipient] = useState<CareRecipient | null>(null)
  const [latest, setLatest] = useState<Handover | null>(null)
  const [latestMissing, setLatestMissing] = useState(false)
  const [latestLoading, setLatestLoading] = useState(false)
  const [draft, setDraft] = useState<Handover | null>(null)
  const [parkedDraftId, setParkedDraftId] = useState<string | null>(null)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [phase, setPhase] = useState<Phase>('ready')
  const [restored, setRestored] = useState(false)
  const [lang, setLang] = useState<LanguageId>(stored.current.language)
  const [transcript, setTranscript] = useState(stored.current.unsentTranscript)
  const [clarificationText, setClarificationText] = useState('')
  const [correctionText, setCorrectionText] = useState('')
  const [questionText, setQuestionText] = useState('')
  const [showCorrect, setShowCorrect] = useState(false)
  const [showAsk, setShowAsk] = useState(false)
  const [candidates, setCandidates] = useState<CorrectionCandidate[] | null>(null)
  const [answer, setAnswer] = useState<QuestionAnswer | null>(null)
  const [speechField, setSpeechField] = useState<SpeechField>('transcript')
  const [freshCategories, setFreshCategories] = useState<Set<string>>(new Set())
  const [pendingSwitch, setPendingSwitch] = useState<CareRecipient | null>(null)
  const [profileOpen, setProfileOpen] = useState(false)
  const profileRef = useRef<HTMLDivElement>(null)
  transcriptRef.current = transcript
  clarificationRef.current = clarificationText
  correctionRef.current = correctionText
  questionRef.current = questionText
  caregiverRef.current = caregiverId
  recipientRef.current = recipient
  recipientsRef.current = recipients

  useEffect(() => {
    let active = true
    const desk = readDesk()
    const saved = stored.current
    const requestedId = desk.patientId || saved.patientId
    const draftId = saved.draftId
    const latestRequest = requestedId ? settle(getLatest(requestedId)) : null
    const draftRequest = draftId ? settle(getHandover(draftId)) : null
    const summaryRequest = draftId ? settle(getSummary(draftId)) : null
    void (async () => {
      try {
        const [caregiverList, recipientList] = await Promise.all([listCaregivers(), listRecipients()])
        if (!active) return
        const people = caregiverList.caregivers
        const patients = recipientList.care_recipients
        const chosenPatient = patients.find((person) => person.id === requestedId) ?? null
        const preferredCaregiver =
          people.find((person) => person.id === (desk.caregiverId || saved.caregiverId)) ?? people[0] ?? null
        setCaregivers(people)
        setRecipients(patients)
        setSection(desk.section)
        setCaregiverId(
          chosenPatient
            ? caregiverFor(chosenPatient, preferredCaregiver?.id ?? null)
            : (preferredCaregiver?.id ?? null),
        )
        setRecipient(chosenPatient)
        if (chosenPatient && latestRequest) setLatestLoading(true)
        setLoading(false)
        const followUps: Promise<void>[] = []
        if (chosenPatient && latestRequest && requestedId === chosenPatient.id) {
          followUps.push(
            applySettledLatest(latestRequest, patientGenRef.current, () => active && patientGenRef.current === 0),
          )
        }
        if (draftRequest && draftId) {
          followUps.push(
            (async () => {
              const result = await draftRequest
              if (!active) return
              if (!result.ok) {
                const apiError = toApiError(result.error)
                if (apiError.code !== 'not_found') setActionError(apiError)
                return
              }
              const existing = result.value
              if (existing.status !== 'draft') return
              const owner = patients.find((person) => person.id === existing.care_recipient_id) ?? null
              const showHere = !chosenPatient || chosenPatient.id === existing.care_recipient_id
              if (showHere && owner) {
                if (!chosenPatient) {
                  setRecipient(owner)
                  setCaregiverId(existing.caregiver_id)
                  void loadLatest(owner.id, patientGenRef.current, active)
                }
                draftRef.current = existing
                setDraft(existing)
                setPhase('review')
                setTranscript('')
                setRestored(true)
                const summary = summaryRequest ? await summaryRequest : await settle(getSummary(existing.id))
                if (!active) return
                if (summary.ok) setSummary(summary.value)
                else {
                  setActionError(toApiError(summary.error))
                  setSummaryRetry(true)
                }
              } else {
                parkedDraftRef.current = existing
                setParkedDraftId(existing.id)
              }
            })(),
          )
        }
        await Promise.all(followUps)
        if (active) {
          setPersist(true)
          writeDesk(
            {
              section: desk.section,
              caregiverId: preferredCaregiver?.id ?? null,
              patientId: chosenPatient?.id ?? null,
            },
            'replace',
          )
        }
      } catch (error) {
        if (active) setLoadError(toApiError(error))
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    return () => {
      if (freshTimer.current) window.clearTimeout(freshTimer.current)
    }
  }, [])

  useEffect(() => {
    if (!profileOpen) return
    const close = (event: PointerEvent) => {
      if (!profileRef.current?.contains(event.target as Node)) setProfileOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setProfileOpen(false)
    }
    window.addEventListener('pointerdown', close)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('pointerdown', close)
      window.removeEventListener('keydown', onKey)
    }
  }, [profileOpen])

  useEffect(() => {
    const onPop = () => {
      if (routeOf(window.location.pathname) !== '/app') return
      const desk = readDesk()
      setSection(desk.section)
      const patient = recipientsRef.current.find((item) => item.id === desk.patientId) ?? null
      if (patient && patient.id !== recipientRef.current?.id) {
        requestPatientRef.current(patient, 'replace')
      }
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  useEffect(() => {
    if (!persist) return
    writeSession({
      caregiverId,
      patientId: recipient?.id ?? null,
      section,
      draftId: draft?.status === 'draft' ? draft.id : parkedDraftId,
      unsentTranscript: transcript,
      language: lang,
    })
  }, [persist, caregiverId, recipient, section, draft, parkedDraftId, transcript, lang])

  function remember(handover: Handover) {
    draftRef.current = handover
    setDraft(handover)
    setPhase(handover.status === 'confirmed' ? 'saved' : 'review')
  }

  function acceptSaved(handover: Handover) {
    draftRef.current = null
    parkedDraftRef.current = null
    setParkedDraftId(null)
    setDraft(null)
    setSummary(null)
    setLatest(handover)
    setLatestMissing(false)
    setPhase('saved')
    setCandidates(null)
    setShowCorrect(false)
    setRestored(false)
    setClarificationText('')
    setCorrectionText('')
    lastPhraseRef.current = ''
  }

  function markFresh(categories: Set<string>) {
    setFreshCategories(categories)
    if (freshTimer.current) window.clearTimeout(freshTimer.current)
    freshTimer.current = window.setTimeout(() => setFreshCategories(new Set()), 1600)
  }

  async function applySettledLatest(
    request: Promise<Settled<Handover>>,
    generation: number,
    stillCurrent: () => boolean,
  ) {
    const result = await request
    if (!stillCurrent() || patientGenRef.current !== generation) return
    if (result.ok) {
      setLatest(result.value)
      setLatestMissing(false)
    } else {
      const apiError = toApiError(result.error)
      setLatest(null)
      if (apiError.code === 'no_confirmed_handover') setLatestMissing(true)
      else setActionError(apiError)
    }
    if (stillCurrent() && patientGenRef.current === generation) setLatestLoading(false)
  }

  async function loadLatest(patientId: string, generation: number, active = true) {
    setLatestLoading(true)
    setLatest(null)
    setLatestMissing(false)
    try {
      const latestHandover = await getLatest(patientId)
      if (!active || patientGenRef.current !== generation) return
      setLatest(latestHandover)
      setLatestMissing(false)
    } catch (error) {
      if (!active || patientGenRef.current !== generation) return
      const apiError = toApiError(error)
      if (apiError.code === 'no_confirmed_handover') {
        setLatest(null)
        setLatestMissing(true)
      } else {
        setLatest(null)
        setActionError(apiError)
      }
    } finally {
      if (active && patientGenRef.current === generation) setLatestLoading(false)
    }
  }

  function openPatient(patient: CareRecipient, mode: 'push' | 'replace') {
    const generation = patientGenRef.current + 1
    patientGenRef.current = generation
    lastPhraseRef.current = ''
    const caregiver = caregiverFor(patient, caregiverRef.current)
    caregiverRef.current = caregiver
    recipientRef.current = patient
    setCaregiverId(caregiver)
    setRecipient(patient)
    setSection('patients')
    setAnswer(null)
    setShowAsk(false)
    setQuestionText('')
    setFreshCategories(new Set())
    setTranscript('')
    const parked = parkedDraftRef.current
    const activeDraft = draftRef.current
    const own =
      [activeDraft, parked].find(
        (item) => item && item.status === 'draft' && item.care_recipient_id === patient.id,
      ) ?? null
    if (own) {
      if (parked?.id === own.id) {
        parkedDraftRef.current = null
        setParkedDraftId(null)
      }
      remember(own)
      setRestored(true)
      void refreshSummary(own.id).catch((error: unknown) => {
        setActionError(toApiError(error))
        setSummaryRetry(true)
      })
    } else {
      if (activeDraft && activeDraft.status === 'draft' && activeDraft.care_recipient_id !== patient.id) {
        parkedDraftRef.current = activeDraft
        setParkedDraftId(activeDraft.id)
      }
      draftRef.current = null
      setDraft(null)
      setSummary(null)
      setPhase('ready')
      setRestored(false)
      setShowCorrect(false)
      setCandidates(null)
    }
    writeDesk({ section: 'patients', caregiverId: caregiver, patientId: patient.id }, mode)
    void loadLatest(patient.id, generation)
  }

  function requestPatient(patient: CareRecipient, mode: 'push' | 'replace' = 'push') {
    if (recipientRef.current?.id === patient.id) {
      setSection('patients')
      writeDesk(
        { section: 'patients', caregiverId: caregiverRef.current, patientId: patient.id },
        mode,
      )
      return
    }
    const current = draftRef.current
    const unsent = transcriptRef.current.trim().length > 0 && recipientRef.current !== null
    const leavingDraft = current?.status === 'draft' && current.care_recipient_id !== patient.id
    if (leavingDraft || unsent) {
      setPendingSwitch(patient)
      return
    }
    openPatient(patient, mode)
  }
  requestPatientRef.current = requestPatient

  function chooseCaregiver(id: string) {
    if (draftRef.current) return
    setCaregiverId(id)
    writeDesk(
      { section, caregiverId: id, patientId: recipientRef.current?.id ?? null },
      'replace',
    )
  }

  function chooseSection(next: DeskSection) {
    setSection(next)
    writeDesk(
      { section: next, caregiverId: caregiverRef.current, patientId: recipientRef.current?.id ?? null },
      'push',
    )
  }

  function keepDraft() {
    setPendingSwitch(null)
    writeDesk(
      {
        section: 'patients',
        caregiverId: caregiverRef.current,
        patientId: recipientRef.current?.id ?? null,
      },
      'replace',
    )
  }

  async function discardAndSwitch() {
    const next = pendingSwitch
    setPendingSwitch(null)
    if (!next) return
    await chainRef.current
    const current = draftRef.current
    if (current?.status === 'draft') {
      try {
        await discardDraft(current.id)
      } catch (error) {
        setActionError(toApiError(error))
        return
      }
      if (parkedDraftRef.current?.id === current.id) {
        parkedDraftRef.current = null
        setParkedDraftId(null)
      }
      draftRef.current = null
      setDraft(null)
      setSummary(null)
      setPhase('ready')
    }
    setTranscript('')
    openPatient(next, 'push')
  }

  async function applyFailure(error: unknown) {
    const apiError = toApiError(error)
    if (apiError.code === 'ambiguous_correction') {
      setCandidates(correctionCandidates(apiError.details))
      setShowCorrect(true)
    }
    const current = draftRef.current
    if (
      current &&
      (apiError.code === 'revision_conflict' ||
        apiError.code === 'confirmed_immutable' ||
        apiError.code === 'unresolved_ambiguity' ||
        apiError.code === 'wrong_clarification' ||
        apiError.code === 'no_pending_clarification')
    ) {
      try {
        const fresh = await getHandover(current.id)
        if (fresh.care_recipient_id !== recipientRef.current?.id) return
        if (fresh.status === 'confirmed') {
          acceptSaved(fresh)
        } else {
          draftRef.current = fresh
          setDraft(fresh)
          setSummary(await getSummary(fresh.id))
          setPhase('review')
        }
      } catch {
        // The spoken error still explains what happened.
      }
    }
    setActionError(apiError)
  }

  function guard(task: () => Promise<void>) {
    if (busyRef.current) return
    retryRef.current = () => guard(task)
    busyRef.current = true
    setBusy(true)
    setActionError(null)
    voice.clearMicError()
    void task()
      .then(() => {
        retryRef.current = null
      })
      .catch((error: unknown) => applyFailure(error))
      .finally(() => {
        busyRef.current = false
        setBusy(false)
      })
  }

  async function refreshSummary(id: string) {
    try {
      setSummary(await getSummary(id))
    } catch (error) {
      retryRef.current = () => {
        const currentId = draftRef.current?.id
        if (!currentId) return
        guard(async () => {
          setSummary(await getSummary(currentId))
        })
      }
      throw error
    }
  }

  function enqueuePhrase(raw: string) {
    const phrase = raw.trim()
    const key = normalizePhrase(phrase)
    if (!key || key === lastPhraseRef.current) return
    const patientId = recipientRef.current?.id
    const caregiver = caregiverRef.current
    if (!patientId || !caregiver) {
      setActionError(
        new ApiError(422, 'not_found', 'Choose a patient first.', 'Choose a patient first.'),
      )
      return
    }
    lastPhraseRef.current = key
    const generation = patientGenRef.current
    pendingPhrases.current += 1
    setPlacing(true)
    setActionError(null)
    chainRef.current = chainRef.current
      .then(async () => {
        if (patientGenRef.current !== generation || recipientRef.current?.id !== patientId) return
        const before = draftRef.current
        let handover: Handover
        let duplicate = false
        try {
          if (!before || before.status !== 'draft' || before.care_recipient_id !== patientId) {
            handover = await createDraft({
              caregiver_id: caregiver,
              care_recipient_id: patientId,
              transcript: phrase,
            })
          } else {
            try {
              const result = await appendUtterance(before.id, {
                transcript: phrase,
                expected_revision: before.revision,
              })
              handover = result.handover
              duplicate = result.duplicate
            } catch (error) {
              const apiError = toApiError(error)
              if (apiError.code !== 'revision_conflict') throw error
              const fresh = await getHandover(before.id)
              const result = await appendUtterance(fresh.id, {
                transcript: phrase,
                expected_revision: fresh.revision,
              })
              handover = result.handover
              duplicate = result.duplicate
            }
          }
        } catch (error) {
          lastPhraseRef.current = ''
          if (patientGenRef.current === generation) setActionError(toApiError(error))
          return
        }
        if (patientGenRef.current !== generation || recipientRef.current?.id !== patientId) return
        if (!duplicate) {
          const previous = new Set((before?.observations ?? []).map((item) => item.id))
          markFresh(new Set(handover.observations.filter((item) => !previous.has(item.id)).map((item) => item.category)))
        }
        remember(handover)
        setTranscript('')
        setRestored(false)
        try {
          await refreshSummary(handover.id)
        } catch (error) {
          setActionError(toApiError(error))
          setSummaryRetry(true)
        }
      })
      .finally(() => {
        pendingPhrases.current -= 1
        if (pendingPhrases.current <= 0) {
          pendingPhrases.current = 0
          setPlacing(false)
        }
      })
  }

  function hold(field: SpeechField) {
    if (busy) return
    setSpeechField(field)
    voice.start(recognitionLang(lang), (chunk) => {
      if (field === 'transcript') {
        enqueuePhrase(chunk)
        return
      }
      const append = (current: string) => (current.trim() ? `${current.trim()} ${chunk}` : chunk)
      if (field === 'clarification') setClarificationText(append)
      if (field === 'correction') setCorrectionText(append)
      if (field === 'question') setQuestionText(append)
    })
  }

  function submitClarification(explicit?: string) {
    guard(async () => {
      await chainRef.current
      const current = draftRef.current
      const text = (explicit ?? clarificationRef.current).trim()
      if (!current) return
      if (!text) {
        throw new ApiError(422, 'empty_transcript', 'The reply is empty.', 'The reply is empty.')
      }
      const updated = await sendClarification(current.id, {
        response: text,
        expected_revision: current.revision,
        ...(current.pending_clarification ? { clarification_id: current.pending_clarification.id } : {}),
      })
      if (updated.care_recipient_id !== recipientRef.current?.id) return
      remember(updated)
      setClarificationText('')
      await refreshSummary(updated.id)
    })
  }

  function submitCorrection(observationId?: string) {
    guard(async () => {
      await chainRef.current
      const current = draftRef.current
      const text = correctionRef.current.trim()
      if (!current) return
      if (!text) {
        throw new ApiError(422, 'empty_transcript', 'The correction is empty.', 'The correction is empty.')
      }
      const result = await sendCorrection(current.id, {
        transcript: text,
        expected_revision: current.revision,
        ...(observationId ? { observation_id: observationId } : {}),
      })
      if (result.handover.care_recipient_id !== recipientRef.current?.id) return
      remember(result.handover)
      setCorrectionText('')
      await refreshSummary(result.handover.id)
      setCandidates(null)
      setShowCorrect(false)
    })
  }

  function submitConfirm() {
    guard(async () => {
      await chainRef.current
      const current = draftRef.current
      if (!current) return
      const saved = await confirmHandover(current.id, {
        revision: current.revision,
        confirm: true,
      })
      if (saved.status !== 'confirmed') {
        throw new ApiError(409, 'not_confirmed', 'The handover was not saved.', 'The handover was not saved.')
      }
      if (saved.care_recipient_id !== recipientRef.current?.id) return
      acceptSaved(saved)
    })
  }

  function submitQuestion() {
    guard(async () => {
      const person = recipientRef.current
      const text = questionRef.current.trim()
      if (!person) return
      if (!text) {
        throw new ApiError(422, 'empty_transcript', 'The question is empty.', 'The question is empty.')
      }
      setAnswer(await askQuestion(person.id, text))
    })
  }

  const status = statusOf({
    requesting: voice.requesting,
    listening: voice.listening,
    processing: voice.finishing || placing || busy,
    failed: Boolean(actionError || voice.micError),
    phase,
  })
  const micNote = micMessage(voice.supported, voice.micError)
  const selectedCaregiver = caregivers.find((person) => person.id === caregiverId) ?? null
  const profileCaregiver =
    caregivers.find((person) => person.id === (draft?.caregiver_id ?? caregiverId)) ?? null
  const profileChoices = recipient ? recipient.assigned_caregivers : caregivers
  const pending = draft?.pending_clarification ?? null
  const indicInput = lang !== 'en'
  const assigned = recipient?.assigned_caregivers ?? []

  return (
    <main className="desk" id="workspace" aria-busy={loading || busy}>
      <aside className="sidebar" aria-label="Desk">
        <button
          type="button"
          className={section === 'caregivers' ? 'nav-item is-on' : 'nav-item'}
          aria-current={section === 'caregivers' ? 'page' : undefined}
          onClick={() => chooseSection('caregivers')}
        >
          Caregivers
        </button>
        <button
          type="button"
          className={section === 'patients' ? 'nav-item is-on' : 'nav-item'}
          aria-current={section === 'patients' ? 'page' : undefined}
          onClick={() => chooseSection('patients')}
        >
          Patients
        </button>
      </aside>
      <div className="desk-main">
        <header className="app-bar">
          <TextLink className="brand" to="/">
            SaathNote
          </TextLink>
          {profileCaregiver ? (
            <div className="profile" ref={profileRef}>
              <button
                type="button"
                className="profile-button"
                aria-expanded={profileOpen}
                aria-controls="profile-panel"
                onClick={() => setProfileOpen((open) => !open)}
              >
                <span className="profile-mark" aria-hidden="true">
                  {initials(profileCaregiver.name)}
                </span>
                <span className="profile-name">{profileCaregiver.name}</span>
              </button>
              {profileOpen ? (
                <div id="profile-panel" className="profile-panel" role="region" aria-label="Profile">
                  <p className="status">Profile</p>
                  <h2 className="block-title">{profileCaregiver.name}</h2>
                  <p>{profileCaregiver.shift_label}</p>
                  <p className="meta">
                    Languages:{' '}
                    {profileCaregiver.languages
                      .map((code) => LANGUAGES.find((item) => item.id === code)?.label ?? code)
                      .join(', ') || 'Not listed'}
                  </p>
                  <h3 className="block-title">Record as</h3>
                  {draft ? (
                    <p className="hint">This draft stays with {profileCaregiver.name}.</p>
                  ) : null}
                  <ul className="profile-list">
                    {profileChoices.map((person) => (
                      <li key={person.id}>
                        <button
                          type="button"
                          className={
                            person.id === profileCaregiver.id
                              ? 'person profile-choice is-selected'
                              : 'person profile-choice'
                          }
                          aria-current={person.id === profileCaregiver.id ? 'true' : undefined}
                          disabled={Boolean(draft) && person.id !== profileCaregiver.id}
                          onClick={() => chooseCaregiver(person.id)}
                        >
                          {person.name}
                          <span className="qty"> · {person.shift_label}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </header>
        {loadError ? (
          <section className="panel">
            <p className="status">Error</p>
            <h1 className="section-title">SaathNote cannot reach the service.</h1>
            <p className="lede">{loadError.speakText}</p>
            <button type="button" className="pill pill-primary" onClick={() => window.location.reload()}>
              Try again
            </button>
          </section>
        ) : null}
        {!loading && !loadError && section === 'caregivers' ? (
          <CaregiverDirectory
            caregivers={caregivers}
            caregiverId={caregiverId}
            onSelect={(id) => {
              setCaregiverId(id)
              writeDesk(
                { section: 'caregivers', caregiverId: id, patientId: recipient?.id ?? null },
                'replace',
              )
            }}
            onOpenPatient={(person) => {
              const full = recipients.find((item) => item.id === person.id)
              if (full) requestPatient(full)
            }}
          />
        ) : null}
        {!loading && !loadError && section === 'patients' ? (
          <>
            {recipients.length === 0 ? (
              <section className="panel">
                <h1 className="section-title">No patients in this demo.</h1>
                <p className="instruction">The service returned an empty patient list.</p>
              </section>
            ) : (
              <ul className="people" aria-label="Patients">
                {recipients.map((person) => (
                  <li key={person.id}>
                    <button
                      type="button"
                      className={recipient?.id === person.id ? 'person is-selected' : 'person'}
                      aria-current={recipient?.id === person.id ? 'true' : undefined}
                      onClick={() => requestPatient(person)}
                    >
                      {person.name}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {recipient ? (
              <div className="workspace">
                <section className="panel" aria-labelledby="record-heading">
                  <p className="status" role="status">
                    {status}
                  </p>
                  <h1 id="record-heading" className="section-title">
                    {recipient.name}
                  </h1>
                  {draft ? <p className="meta">Revision {draft.revision}</p> : null}
                  {assigned.length === 0 ? (
                    <p className="hint">No caregiver is assigned to this patient.</p>
                  ) : null}
                  {phase === 'saved' ? (
                    <p className="hint">
                      The last handover is saved. The next caregiver can ask about it, or you can record another.
                    </p>
                  ) : null}
                  <p className="instruction">Nothing is saved until you confirm.</p>
                  <LanguagePicker lang={lang} onChange={setLang} />
                  <p className="hint">Recognition uses the selected language only.</p>
                  {micNote ? <p className="hint">{micNote}</p> : null}
                  <HoldToTalk
                    label={voice.listening && speechField === 'transcript' ? 'Release to finish' : 'Record handover'}
                    listening={voice.listening && speechField === 'transcript'}
                    disabled={busy || !voice.supported || !caregiverId}
                    onStart={() => hold('transcript')}
                    onStop={voice.stop}
                  />
                  <div className="live-transcript" aria-live="polite">
                    {draft?.original_transcript ? (
                      <p className={isIndic(draft.original_transcript) ? 'committed text-indic' : 'committed'}>
                        {draft.original_transcript}
                      </p>
                    ) : null}
                    {voice.listening && speechField === 'transcript' && voice.interim ? (
                      <p className="interim">Hearing: {voice.interim}</p>
                    ) : null}
                  </div>
                  <form
                    className="stack"
                    onSubmit={(event) => {
                      event.preventDefault()
                      const text = transcriptRef.current.trim()
                      if (!text) {
                        setActionError(
                          new ApiError(422, 'empty_transcript', 'The handover is empty.', 'The handover is empty.'),
                        )
                        return
                      }
                      enqueuePhrase(text)
                    }}
                  >
                    <label className="field">
                      <span>Type a phrase</span>
                      <textarea
                        value={transcript}
                        maxLength={4000}
                        rows={3}
                        className={indicInput || isIndic(transcript) ? 'text-indic' : undefined}
                        onChange={(event) => setTranscript(event.target.value)}
                      />
                    </label>
                    <button type="submit" className="pill pill-secondary" disabled={busy || !caregiverId}>
                      Add to handover
                    </button>
                  </form>

                  {draft ? (
                    <>
                      {restored ? <p className="hint">This draft was restored in this browser.</p> : null}
                      <Facts handover={draft} freshCategories={freshCategories} />
                      {pending ? (
                        <form
                          className="stack inset"
                          onSubmit={(event) => {
                            event.preventDefault()
                            submitClarification(clarificationText)
                          }}
                        >
                          <h2 className="block-title">One question</h2>
                          <p className={isIndic(pending.prompt) ? 'text-indic' : undefined}>{pending.prompt}</p>
                          {pending.kind === 'missing_category' ? (
                            <p className="hint">You can save without answering. The category stays not recorded.</p>
                          ) : (
                            <p className="hint">Say the detail, or say you don’t know. SaathNote will not guess.</p>
                          )}
                          {voice.canSpeak ? (
                            <button
                              type="button"
                              className="text-button"
                              onClick={() => voice.speakText(pending.speak_text)}
                            >
                              Hear question
                            </button>
                          ) : null}
                          <HoldToTalk
                            label="Hold to answer"
                            listening={voice.listening && speechField === 'clarification'}
                            disabled={busy || !voice.supported}
                            onStart={() => hold('clarification')}
                            onStop={voice.stop}
                          />
                          {voice.listening && speechField === 'clarification' && voice.interim ? (
                            <p className="interim">Hearing: {voice.interim}</p>
                          ) : null}
                          <label className="field">
                            <span>Type the answer</span>
                            <textarea
                              value={clarificationText}
                              maxLength={1000}
                              rows={3}
                              className={indicInput || isIndic(clarificationText) ? 'text-indic' : undefined}
                              onChange={(event) => setClarificationText(event.target.value)}
                            />
                          </label>
                          <div className="row">
                            <button type="submit" className="pill pill-primary" disabled={busy}>
                              Send answer
                            </button>
                            {pending.kind === 'missing_category' ? (
                              <button
                                type="button"
                                className="pill pill-secondary"
                                disabled={busy}
                                onClick={() => submitClarification('skip')}
                              >
                                Skip
                              </button>
                            ) : null}
                            <button
                              type="button"
                              className="pill pill-secondary"
                              disabled={busy}
                              onClick={() => submitClarification("don't know")}
                            >
                              Don’t know
                            </button>
                          </div>
                        </form>
                      ) : null}
                      {showCorrect ? (
                        <form
                          className="stack inset"
                          onSubmit={(event) => {
                            event.preventDefault()
                            submitCorrection()
                          }}
                        >
                          <h2 className="block-title">Change one detail</h2>
                          <p className="hint">
                            For example: “Change one glass to two glasses.” “She slept for one hour.” “Remove the
                            water observation.”
                          </p>
                          <HoldToTalk
                            label="Hold to correct"
                            listening={voice.listening && speechField === 'correction'}
                            disabled={busy || !voice.supported}
                            onStart={() => hold('correction')}
                            onStop={voice.stop}
                          />
                          {voice.listening && speechField === 'correction' && voice.interim ? (
                            <p className="interim">Hearing: {voice.interim}</p>
                          ) : null}
                          <label className="field">
                            <span>Type the correction</span>
                            <textarea
                              value={correctionText}
                              maxLength={1000}
                              rows={3}
                              className={indicInput || isIndic(correctionText) ? 'text-indic' : undefined}
                              onChange={(event) => setCorrectionText(event.target.value)}
                            />
                          </label>
                          {candidates && candidates.length > 0 ? (
                            <div className="stack">
                              <p className="hint">That matches more than one observation. Choose one.</p>
                              {candidates.map((candidate) => (
                                <button
                                  key={candidate.id}
                                  type="button"
                                  className="pill pill-secondary"
                                  disabled={busy}
                                  onClick={() => submitCorrection(candidate.id)}
                                >
                                  {CATEGORY_LABEL[candidate.category] ?? 'Observation'}: {candidate.source_wording}
                                </button>
                              ))}
                            </div>
                          ) : null}
                          <div className="row">
                            <button type="submit" className="pill pill-primary" disabled={busy}>
                              Apply correction
                            </button>
                            <button type="button" className="text-button" onClick={() => setShowCorrect(false)}>
                              Close
                            </button>
                          </div>
                        </form>
                      ) : (
                        <button type="button" className="text-button" onClick={() => setShowCorrect(true)}>
                          Correct an observation
                        </button>
                      )}
                      <div className="confirm-block">
                        {summary?.can_confirm ? (
                          <button type="button" className="pill pill-primary" disabled={busy} onClick={submitConfirm}>
                            Confirm revision {draft.revision}
                          </button>
                        ) : (
                          <p className="hint">
                            {summary
                              ? summary.confirm_blockers.map((code) => blockerLabel(code)).join(' ')
                              : 'The summary has not loaded, so this cannot be saved yet.'}
                          </p>
                        )}
                        {voice.canSpeak ? (
                          <button
                            type="button"
                            className="pill pill-secondary"
                            onClick={() => voice.speakText(summary?.speak_text || draft.speak_text)}
                          >
                            Hear summary
                          </button>
                        ) : (
                          <p className="hint">This browser cannot read aloud. The words are on screen.</p>
                        )}
                      </div>
                    </>
                  ) : (
                    <p className="hint">Nothing recorded for this shift yet.</p>
                  )}
                  {actionError ? (
                    <div className="banner" role="alert">
                      <p>{actionError.speakText}</p>
                      <button
                        type="button"
                        className="pill pill-secondary"
                        onClick={() => {
                          if (summaryRetry && draftRef.current) {
                            const id = draftRef.current.id
                            guard(async () => {
                              await refreshSummary(id)
                              setSummaryRetry(false)
                            })
                            return
                          }
                          retryRef.current?.()
                        }}
                      >
                        Try again
                      </button>
                    </div>
                  ) : null}
                </section>
                <section className="panel panel-quiet" aria-labelledby="latest-heading">
                  <h2 id="latest-heading" className="section-title">
                    Latest confirmed handover
                  </h2>
                  {latestLoading ? <p className="hint">Loading this patient’s last saved handover.</p> : null}
                  {!latestLoading && latest ? (
                    <>
                      <p className="meta">
                        {latest.caregiver_name}
                        <span> · {formatWhen(latest.confirmed_at)}</span>
                      </p>
                      <Facts handover={latest} />
                      <div className="row">
                        {voice.canSpeak ? (
                          <button
                            type="button"
                            className="pill pill-secondary"
                            onClick={() => voice.speakText(latest.speak_text)}
                          >
                            Hear handover
                          </button>
                        ) : (
                          <p className="hint">This browser cannot read aloud. The words are on screen.</p>
                        )}
                        <button type="button" className="pill pill-primary" onClick={() => setShowAsk((open) => !open)}>
                          {showAsk ? 'Close question' : 'Ask a question'}
                        </button>
                      </div>
                      {showAsk ? (
                        <form
                          className="stack"
                          onSubmit={(event) => {
                            event.preventDefault()
                            submitQuestion()
                          }}
                        >
                          <p className="hint">
                            Asking as {selectedCaregiver?.name ?? 'the selected caregiver'}. Answers use only the
                            latest confirmed handover for {recipient.name}.
                          </p>
                          <HoldToTalk
                            label="Hold to ask"
                            listening={voice.listening && speechField === 'question'}
                            disabled={busy || !voice.supported}
                            onStart={() => hold('question')}
                            onStop={voice.stop}
                          />
                          {voice.listening && speechField === 'question' && voice.interim ? (
                            <p className="interim">Hearing: {voice.interim}</p>
                          ) : null}
                          <label className="field">
                            <span>Type the question</span>
                            <textarea
                              value={questionText}
                              maxLength={500}
                              rows={3}
                              className={indicInput || isIndic(questionText) ? 'text-indic' : undefined}
                              onChange={(event) => setQuestionText(event.target.value)}
                            />
                          </label>
                          <button type="submit" className="pill pill-primary" disabled={busy}>
                            Ask
                          </button>
                          {answer ? (
                            <div className="answer">
                              <p className="fact-state">{informationLabel(answer.information_status)}</p>
                              <p className={isIndic(answer.answer_text) ? 'text-indic' : undefined}>
                                {answer.answer_text}
                              </p>
                              {voice.canSpeak ? (
                                <button
                                  type="button"
                                  className="text-button"
                                  onClick={() => voice.speakText(answer.speak_text)}
                                >
                                  Hear answer
                                </button>
                              ) : null}
                            </div>
                          ) : null}
                        </form>
                      ) : null}
                    </>
                  ) : null}
                  {!latestLoading && !latest ? (
                    <p className="instruction">
                      {latestMissing
                        ? `Nothing confirmed yet for ${recipient.name}. Questions can be answered only after a handover is saved.`
                        : 'The latest handover could not be read.'}
                    </p>
                  ) : null}
                </section>
              </div>
            ) : (
              <section className="panel empty-desk">
                <h1 className="section-title">Select a patient</h1>
                <p className="instruction">
                  The handover desk shows one patient at a time. Their records are loaded from the service when you
                  choose them.
                </p>
              </section>
            )}
          </>
        ) : null}
      </div>
      {pendingSwitch ? (
        <div className="dialog-backdrop">
          <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="switch-title">
            <h2 id="switch-title" className="block-title">
              This handover is not confirmed
            </h2>
            <p>
              {draft
                ? `The draft for ${draft.care_recipient_name} stays with that patient.`
                : 'The words you typed have not been added.'}{' '}
              Keep them, or discard them, before opening {pendingSwitch.name}.
            </p>
            <div className="row">
              <button type="button" className="pill pill-primary" onClick={keepDraft}>
                Keep draft
              </button>
              <button type="button" className="pill pill-secondary" onClick={() => void discardAndSwitch()}>
                Discard draft
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </main>
  )
}

function CaregiverDirectory({
  caregivers,
  caregiverId,
  onSelect,
  onOpenPatient,
}: {
  caregivers: Caregiver[]
  caregiverId: string | null
  onSelect: (id: string) => void
  onOpenPatient: (patient: CareRecipient) => void
}) {
  const selected = caregivers.find((person) => person.id === caregiverId) ?? null
  if (caregivers.length === 0) {
    return (
      <section className="panel">
        <h1 className="section-title">No caregivers in this demo.</h1>
        <p className="instruction">The service returned an empty caregiver list.</p>
      </section>
    )
  }
  return (
    <div className="directory">
      <ul className="people" aria-label="Caregivers">
        {caregivers.map((person) => (
          <li key={person.id}>
            <button
              type="button"
              className={person.id === selected?.id ? 'person is-selected' : 'person'}
              aria-current={person.id === selected?.id ? 'true' : undefined}
              onClick={() => onSelect(person.id)}
            >
              {person.name}
            </button>
          </li>
        ))}
      </ul>
      {selected ? (
        <section className="panel" aria-labelledby="caregiver-heading">
          <h1 id="caregiver-heading" className="section-title">
            {selected.name}
          </h1>
          <p className="instruction">{selected.shift_label}</p>
          <p className="meta">Languages: {selected.languages.join(', ') || 'Not listed'}</p>
          <h2 className="block-title">Assigned patients</h2>
          {selected.assigned_patients.length === 0 ? (
            <p className="hint">No patients are assigned.</p>
          ) : (
            <ul className="people">
              {selected.assigned_patients.map((person) => (
                <li key={person.id}>
                  <button
                    type="button"
                    className="person"
                    onClick={() =>
                      onOpenPatient({
                        id: person.id,
                        name: person.name,
                        description: person.description,
                        assigned_caregivers: [],
                      })
                    }
                  >
                    {person.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : (
        <section className="panel">
          <h1 className="section-title">Select a caregiver</h1>
          <p className="instruction">Their shift and assigned patients are loaded from the service.</p>
        </section>
      )}
    </div>
  )
}

function LanguagePicker({ lang, onChange }: { lang: LanguageId; onChange: (lang: LanguageId) => void }) {
  return (
    <fieldset className="langs">
      <legend>Language</legend>
      <div className="row">
        {LANGUAGES.map((item) => (
          <label key={item.id} className={lang === item.id ? 'chip chip-on' : 'chip'}>
            <input
              type="radio"
              name="recognition-language"
              value={item.id}
              checked={lang === item.id}
              onChange={() => onChange(item.id)}
            />
            {item.label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function statusOf(input: {
  requesting: boolean
  listening: boolean
  processing: boolean
  failed: boolean
  phase: Phase
}): string {
  if (input.requesting) return 'Requesting permission'
  if (input.listening) return 'Listening'
  if (input.processing) return 'Processing'
  if (input.failed) return 'Error'
  if (input.phase === 'review') return 'Needs review'
  if (input.phase === 'saved') return 'Saved'
  return 'Ready'
}

function micMessage(supported: boolean, problem: MicProblem | null): string | null {
  if (!supported || problem === 'unsupported') {
    return 'This browser has no speech recognition. Type the handover instead.'
  }
  if (problem === 'denied') {
    return 'The microphone is blocked. Allow it in the browser settings, or type the handover.'
  }
  if (problem === 'missing') {
    return 'No microphone was found. Type the handover instead.'
  }
  if (problem === 'failed') {
    return 'The microphone could not be used. Type the handover instead.'
  }
  return null
}

type Settled<T> = { ok: true; value: T } | { ok: false; error: unknown }

function settle<T>(promise: Promise<T>): Promise<Settled<T>> {
  return promise.then(
    (value) => ({ ok: true, value }),
    (error: unknown) => ({ ok: false, error }),
  )
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  return parts
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}

function caregiverFor(patient: CareRecipient, preferred: string | null): string | null {
  const assigned = patient.assigned_caregivers
  if (preferred && assigned.some((person) => person.id === preferred)) return preferred
  return assigned[0]?.id ?? preferred
}

function normalizePhrase(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}
