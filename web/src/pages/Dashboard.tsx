import { useEffect, useRef, useState } from 'react'
import {
  ApiError,
  askQuestion,
  confirmHandover,
  correctionCandidates,
  createDraft,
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
import {
  blockerLabel,
  formatWhen,
  informationLabel,
  isIndic,
  LANGUAGES,
  recognitionLang,
  type LanguageId,
} from '../format'
import { readSession, writeSession } from '../session'
import { useVoice, type MicProblem } from '../useVoice'

type Phase = 'ready' | 'review' | 'saved'
type SpeechField = 'transcript' | 'clarification' | 'correction' | 'question'

const CATEGORY_LABEL: Record<string, string> = {
  meals: 'Meals',
  fluids: 'Fluids',
  rest_sleep: 'Rest and sleep',
  bathroom: 'Bathroom',
  mobility: 'Mobility',
  other: 'Other',
}

export function Dashboard() {
  const stored = useRef(readSession())
  const voice = useVoice()
  const draftRef = useRef<Handover | null>(null)
  const busyRef = useRef(false)
  const retryRef = useRef<(() => void) | null>(null)
  const transcriptRef = useRef('')
  const clarificationRef = useRef('')
  const correctionRef = useRef('')
  const questionRef = useRef('')
  const caregiverRef = useRef<string | null>(null)
  const recipientRef = useRef<CareRecipient | null>(null)
  const [persist, setPersist] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<ApiError | null>(null)
  const [actionError, setActionError] = useState<ApiError | null>(null)
  const [summaryRetry, setSummaryRetry] = useState(false)
  const [busy, setBusy] = useState(false)
  const [caregivers, setCaregivers] = useState<Caregiver[]>([])
  const [caregiverId, setCaregiverId] = useState<string | null>(stored.current.caregiverId)
  const [recipient, setRecipient] = useState<CareRecipient | null>(null)
  const [latest, setLatest] = useState<Handover | null>(null)
  const [latestMissing, setLatestMissing] = useState(false)
  const [draft, setDraft] = useState<Handover | null>(null)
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
  transcriptRef.current = transcript
  clarificationRef.current = clarificationText
  correctionRef.current = correctionText
  questionRef.current = questionText
  caregiverRef.current = caregiverId
  recipientRef.current = recipient

  useEffect(() => {
    let active = true
    void (async () => {
      try {
        const [caregiverList, recipientList] = await Promise.all([listCaregivers(), listRecipients()])
        if (!active) return
        const people = caregiverList.caregivers
        const recipients = recipientList.care_recipients
        const asha = recipients.find((person) => person.name === 'Asha tai') ?? recipients[0] ?? null
        const chosen = people.find((person) => person.id === stored.current.caregiverId) ?? people[0] ?? null
        setCaregivers(people)
        setCaregiverId(chosen?.id ?? null)
        setRecipient(asha)
        if (!asha) {
          setLatestMissing(true)
        } else {
          try {
            const latestHandover = await getLatest(asha.id)
            if (!active) return
            setLatest(latestHandover)
            setLatestMissing(false)
          } catch (error) {
            if (!active) return
            const apiError = toApiError(error)
            if (apiError.code !== 'no_confirmed_handover') throw error
            setLatest(null)
            setLatestMissing(true)
          }
        }
        const draftId = stored.current.draftId
        if (draftId) {
          try {
            const existing = await getHandover(draftId)
            if (!active) return
            if (existing.status === 'draft') {
              draftRef.current = existing
              setDraft(existing)
              setPhase('review')
              setTranscript('')
              setRestored(true)
              try {
                setSummary(await getSummary(existing.id))
              } catch (summaryError) {
                setActionError(toApiError(summaryError))
                setSummaryRetry(true)
              }
            }
          } catch (error) {
            if (!active) return
            const apiError = toApiError(error)
            if (apiError.code !== 'not_found') setActionError(apiError)
          }
        }
        if (active) setPersist(true)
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
    if (!persist) return
    writeSession({
      caregiverId,
      draftId: draft?.status === 'draft' ? draft.id : null,
      unsentTranscript: phase === 'ready' ? transcript : '',
      language: lang,
    })
  }, [persist, caregiverId, draft, transcript, lang, phase])

  function remember(handover: Handover) {
    draftRef.current = handover
    setDraft(handover)
    setPhase('review')
  }

  function acceptSaved(handover: Handover) {
    draftRef.current = null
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

  function hold(field: SpeechField) {
    if (busy) return
    setSpeechField(field)
    voice.start(recognitionLang(lang), (chunk) => {
      const append = (current: string) => (current.trim() ? `${current.trim()} ${chunk}` : chunk)
      if (field === 'transcript') setTranscript(append)
      if (field === 'clarification') setClarificationText(append)
      if (field === 'correction') setCorrectionText(append)
      if (field === 'question') setQuestionText(append)
    })
  }

  function submitHandover() {
    guard(async () => {
      const text = transcriptRef.current.trim()
      const caregiver = caregiverRef.current
      const person = recipientRef.current
      if (!caregiver || !person) {
        throw new ApiError(422, 'not_found', 'Choose a caregiver and care recipient first.', 'Choose a caregiver first.')
      }
      if (!text) {
        throw new ApiError(422, 'empty_transcript', 'The handover is empty.', 'The handover is empty.')
      }
      const created = await createDraft({
        caregiver_id: caregiver,
        care_recipient_id: person.id,
        transcript: text,
      })
      remember(created)
      setTranscript('')
      setRestored(false)
      await refreshSummary(created.id)
    })
  }

  function submitClarification(explicit?: string) {
    guard(async () => {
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
      remember(updated)
      setClarificationText('')
      await refreshSummary(updated.id)
    })
  }

  function submitCorrection(observationId?: string) {
    guard(async () => {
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
      remember(result.handover)
      setCorrectionText('')
      await refreshSummary(result.handover.id)
      setCandidates(null)
      setShowCorrect(false)
    })
  }

  function submitConfirm() {
    guard(async () => {
      const current = draftRef.current
      if (!current) return
      const saved = await confirmHandover(current.id, {
        revision: current.revision,
        confirm: true,
      })
      if (saved.status !== 'confirmed') {
        throw new ApiError(409, 'not_confirmed', 'The handover was not saved.', 'The handover was not saved.')
      }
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
    processing: voice.finishing || busy,
    failed: Boolean(actionError || voice.micError),
    phase,
  })
  const micNote = micMessage(voice.supported, voice.micError)
  const selectedCaregiver = caregivers.find((person) => person.id === caregiverId) ?? null
  const pending = draft?.pending_clarification ?? null
  const indicInput = lang !== 'en'

  if (loading) {
    return (
      <main className="app-shell" id="workspace" aria-busy="true">
        <p className="status">Loading the handover desk.</p>
      </main>
    )
  }

  if (loadError) {
    return (
      <main className="app-shell" id="workspace">
        <p className="status">Error</p>
        <h1 className="section-title">SaathNote cannot reach the service.</h1>
        <p className="lede">{loadError.speakText}</p>
        <button type="button" className="pill pill-primary" onClick={() => window.location.reload()}>
          Try again
        </button>
      </main>
    )
  }

  return (
    <main className="app-shell" id="workspace" aria-busy={busy}>
      <header className="app-bar">
        <TextLink className="brand" to="/">
          SaathNote
        </TextLink>
        <p className="recipient">{recipient?.name ?? 'No care recipient'}</p>
        <label className="caregiver">
          <span>Caregiver</span>
          <select
            value={caregiverId ?? ''}
            aria-describedby="demo-note"
            onChange={(event) => setCaregiverId(event.target.value)}
          >
            {caregivers.map((person) => (
              <option key={person.id} value={person.id}>
                {person.name} · {person.shift_label}
              </option>
            ))}
          </select>
        </label>
        <p className="demo-label">Fictional demo</p>
      </header>
      <p id="demo-note" className="disclaimer">
        Fictional demo. Records observations—not medical advice or emergency monitoring. Choosing a caregiver
        only labels the note. It does not sign anyone in.
      </p>

      <div className="workspace">
        <section className="panel" aria-labelledby="record-heading">
          <p className="status" role="status">
            {status}
          </p>
          {phase === 'ready' || phase === 'saved' ? (
            <>
              <h1 id="record-heading" className="section-title">
                Record a handover
              </h1>
              {phase === 'saved' ? (
                <p className="hint">
                  The last handover is saved. The next caregiver can ask about it, or you can record another.
                </p>
              ) : null}
              <p className="instruction">
                Hold the microphone and speak what happened this shift. Release to finish, check the words, then send.
              </p>
              <LanguagePicker lang={lang} onChange={setLang} />
              <p className="hint">
                Recognition uses the selected language only. Mixed speech may need the typed box. Accent support is
                not claimed.
              </p>
              {micNote ? <p className="hint">{micNote}</p> : null}
              <HoldToTalk
                label="Hold to speak"
                listening={voice.listening && speechField === 'transcript'}
                disabled={busy || !voice.supported}
                onStart={() => hold('transcript')}
                onStop={voice.stop}
              />
              {voice.listening && speechField === 'transcript' && voice.interim ? (
                <p className="interim" aria-live="polite">
                  Hearing: {voice.interim}
                </p>
              ) : null}
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault()
                  submitHandover()
                }}
              >
                <label className="field">
                  <span>Type the handover</span>
                  <textarea
                    value={transcript}
                    maxLength={4000}
                    rows={4}
                    className={indicInput || isIndic(transcript) ? 'text-indic' : undefined}
                    onChange={(event) => setTranscript(event.target.value)}
                  />
                </label>
                <button type="submit" className="pill pill-primary" disabled={busy || !caregiverId || !recipient}>
                  Send handover
                </button>
              </form>
            </>
          ) : null}

          {phase === 'review' && draft ? (
            <>
              <h1 id="record-heading" className="section-title">
                Check this handover
              </h1>
              <p className="instruction">
                {draft.caregiver_name} for {draft.care_recipient_name}. Revision {draft.revision}.
              </p>
              {restored ? <p className="hint">This draft was restored in this browser.</p> : null}
              {draft.caregiver_id !== caregiverId ? (
                <p className="hint">This draft stays with {draft.caregiver_name}.</p>
              ) : null}
              <blockquote className={isIndic(draft.original_transcript) ? 'quote text-indic' : 'quote'}>
                {draft.original_transcript}
              </blockquote>
              <Facts handover={draft} />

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
                    <button type="button" className="text-button" onClick={() => voice.speakText(pending.speak_text)}>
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
                    <p className="interim" aria-live="polite">
                      Hearing: {voice.interim}
                    </p>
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
                    For example: “Change one glass to two glasses.” “She slept for one hour.” “Remove the water
                    observation.”
                  </p>
                  <HoldToTalk
                    label="Hold to correct"
                    listening={voice.listening && speechField === 'correction'}
                    disabled={busy || !voice.supported}
                    onStart={() => hold('correction')}
                    onStop={voice.stop}
                  />
                  {voice.listening && speechField === 'correction' && voice.interim ? (
                    <p className="interim" aria-live="polite">
                      Hearing: {voice.interim}
                    </p>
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
          ) : null}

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
          {latest ? (
            <>
              <p className="meta">
                {latest.caregiver_name}
                <span> · {formatWhen(latest.confirmed_at)}</span>
              </p>
              <Facts handover={latest} />
              <div className="row">
                {voice.canSpeak ? (
                  <button type="button" className="pill pill-secondary" onClick={() => voice.speakText(latest.speak_text)}>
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
                    Asking as {selectedCaregiver?.name ?? 'the selected caregiver'}. Answers use only the latest
                    confirmed handover for {recipient?.name ?? 'this person'}.
                  </p>
                  <HoldToTalk
                    label="Hold to ask"
                    listening={voice.listening && speechField === 'question'}
                    disabled={busy || !voice.supported}
                    onStart={() => hold('question')}
                    onStop={voice.stop}
                  />
                  {voice.listening && speechField === 'question' && voice.interim ? (
                    <p className="interim" aria-live="polite">
                      Hearing: {voice.interim}
                    </p>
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
                      <p className={isIndic(answer.answer_text) ? 'text-indic' : undefined}>{answer.answer_text}</p>
                      {voice.canSpeak ? (
                        <button type="button" className="text-button" onClick={() => voice.speakText(answer.speak_text)}>
                          Hear answer
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </form>
              ) : null}
            </>
          ) : (
            <p className="instruction">
              {latestMissing
                ? `Nothing confirmed yet${recipient ? ` for ${recipient.name}` : ''}. Questions can be answered only after a handover is saved.`
                : 'The latest handover could not be read.'}
            </p>
          )}
        </section>
      </div>
    </main>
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
