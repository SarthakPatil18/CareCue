import { useEffect, useRef, useState, type RefObject } from 'react'

const DURATION = 7500

/**
 * Illustrative hero sequence. Times follow the landing storyboard.
 * Motion is transform and opacity only, inside a fixed stage.
 */
export function HandoverSequence() {
  const [reduced, setReduced] = useState(() =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  const [time, setTime] = useState(() =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ? DURATION : 0,
  )
  const stageRef = useRef<HTMLDivElement>(null)
  const elapsedRef = useRef(reduced ? DURATION : 0)
  const startRef = useRef<() => void>(() => {})

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)')
    const apply = () => setReduced(media.matches)
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [])

  useEffect(() => {
    if (!reduced) return
    elapsedRef.current = DURATION
    setTime(DURATION)
  }, [reduced])

  useEffect(() => {
    if (reduced) return
    const node = stageRef.current
    if (!node) return
    let raf = 0
    let last = 0
    let looping = false
    let onScreen = false
    let mounted = true

    const alive = () => onScreen && !document.hidden && elapsedRef.current < DURATION

    const tick = (now: number) => {
      if (!mounted || !looping) return
      if (last === 0) last = now
      const delta = Math.min(40, now - last)
      last = now
      if (alive()) {
        elapsedRef.current = Math.min(DURATION, elapsedRef.current + delta)
        setTime(elapsedRef.current)
      }
      if (alive()) raf = requestAnimationFrame(tick)
      else {
        looping = false
        last = 0
      }
    }

    const start = () => {
      if (!mounted || looping || !alive()) return
      looping = true
      last = 0
      raf = requestAnimationFrame(tick)
    }
    startRef.current = start

    const observer = new IntersectionObserver(
      ([entry]) => {
        onScreen = entry.isIntersecting
        start()
      },
      { threshold: 0.3 },
    )
    observer.observe(node)
    const onVisibility = () => start()
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      mounted = false
      looping = false
      cancelAnimationFrame(raf)
      observer.disconnect()
      document.removeEventListener('visibilitychange', onVisibility)
      startRef.current = () => {}
    }
  }, [reduced])

  function replay() {
    if (reduced) return
    elapsedRef.current = 0
    setTime(0)
    startRef.current()
  }

  return (
    <div className="preview">
      <div className="preview-bar">
        <p className="preview-label">Illustrative preview</p>
        {reduced ? null : (
          <button type="button" className="replay" onClick={replay} aria-describedby="preview-desc">
            Replay
          </button>
        )}
      </div>
      <p id="preview-desc" className="sr-only">
        Illustrative preview. A spoken line, she ate lunch and drank water, is organised into Food and Fluids,
        reviewed, and then confirmed for the next caregiver.
      </p>
      {reduced ? <StaticPreview /> : <AnimatedStage time={time} stageRef={stageRef} />}
    </div>
  )
}

function StaticPreview() {
  return (
    <div className="stage" data-phase="confirmed" data-reduced="true" aria-hidden="true">
      <div className="seq-card seq-static">
        <Check />
        <p className="seq-title">Handover confirmed</p>
        <p className="seq-quiet">Ready for the next caregiver.</p>
        <ul className="seq-static-list">
          <li>
            <span>Food</span>
            <span>Ate lunch</span>
          </li>
          <li>
            <span>Fluids</span>
            <span>Drank water</span>
          </li>
        </ul>
      </div>
    </div>
  )
}

function AnimatedStage({
  time,
  stageRef,
}: {
  time: number
  stageRef: RefObject<HTMLDivElement | null>
}) {
  const frame = pose(time)
  return (
    <div
      className="stage"
      ref={stageRef}
      data-phase={frame.phase}
      data-pressed={frame.pressed ? 'true' : 'false'}
      aria-hidden="true"
    >
      <div className="opening" style={frame.opening}>
        <p className="opening-line" style={frame.speak}>
          Speak it.
        </p>
        <p className="opening-line" style={frame.pass}>
          Pass it on.
        </p>
      </div>

      <div className="mover" style={frame.record}>
        <div className="seq-card seq-record">
          <div className="mic-row">
            <span className="mic-wrap">
              <span className="mic-ring" style={frame.ring} />
              <Mic />
            </span>
            <span className="seq-kicker">Asha tai · Handover draft</span>
          </div>
          <p className="seq-line" style={frame.line1}>
            She ate lunch
          </p>
          <p className="seq-line" style={frame.line2}>
            and drank water.
          </p>
        </div>
      </div>

      <div className="mover" style={frame.shell}>
        <div className="seq-card seq-shell">
          <div className="shell-review" style={frame.review}>
            <p className="seq-title">Review handover</p>
            <div className="pill seq-confirm" style={frame.press}>
              Confirm handover
            </div>
          </div>
          <div className="shell-done" style={frame.done}>
            <Check />
            <p className="seq-title">Handover confirmed</p>
            <p className="seq-quiet">Ready for the next caregiver.</p>
          </div>
        </div>
      </div>

      <div className="mover" style={frame.food}>
        <div className="seq-card seq-obs">
          <p className="seq-kicker">Food</p>
          <p className="seq-line">Ate lunch</p>
        </div>
      </div>
      <div className="mover" style={frame.fluid}>
        <div className="seq-card seq-obs">
          <p className="seq-kicker">Fluids</p>
          <p className="seq-line">Drank water</p>
        </div>
      </div>
      <p className="seq-caption" style={frame.caption}>
        Organised into the right sections.
      </p>
    </div>
  )
}

function pose(time: number) {
  const split = spring(segment(time, 2800, 3600))
  const review = spring(segment(time, 4200, 4900))
  const cardIn = spring(segment(time, 980, 1500))
  const speakIn = spring(segment(time, 0, 420))
  const passIn = spring(segment(time, 120, 520))
  const exit = clamp(segment(time, 740, 980))
  const obsIn = clamp(segment(time, 2750, 3150))
  const clear = clamp(segment(time, 5480, 6050))
  const obsOpacity = obsIn * (1 - clear)
  const splitClamped = clamp(split, 0, 1.08)
  const reviewClamped = clamp(review, 0, 1.06)
  const pressWave = segment(time, 5050, 5400)
  const press = pressWave <= 0 ? 0 : pressWave < 0.45 ? pressWave / 0.45 : (1 - pressWave) / 0.55
  const doneIn = spring(segment(time, 6100, 6900))

  const foodX = lerp(lerp(28, 4, splitClamped), 28, reviewClamped)
  const fluidX = lerp(lerp(28, 52, splitClamped), 28, reviewClamped)
  const foodY = lerp(lerp(12, 34, splitClamped), 24, reviewClamped)
  const fluidY = lerp(lerp(32, 34, splitClamped), 43, reviewClamped)
  const obsScale = lerp(lerp(0.92, 1, clamp(split)), 0.98, clamp(review))

  return {
    phase: phaseOf(time),
    pressed: press > 0.65,
    opening: { opacity: 1 - exit, transform: `translateY(${exit * -72}px)` },
    speak: linePose(speakIn),
    pass: linePose(passIn),
    record: {
      opacity: clamp(cardIn) * (1 - clamp(segment(time, 2550, 2900))),
      transform: `translate3d(7%, 16%, 0) translateY(${(1 - clamp(cardIn)) * 18}px) scale(${lerp(0.96, 1, clamp(cardIn))})`,
    },
    line1: { opacity: clamp(segment(time, 1250, 1600)) * (1 - clamp(segment(time, 2480, 2720))), transform: `translateY(${(1 - clamp(segment(time, 1250, 1600))) * 8}px)` },
    line2: { opacity: clamp(segment(time, 1650, 2000)) * (1 - clamp(segment(time, 2480, 2720))), transform: `translateY(${(1 - clamp(segment(time, 1650, 2000))) * 8}px)` },
    ring: ringPose(time),
    food: {
      opacity: obsOpacity,
      transform: `translate3d(${foodX}%, ${foodY}%, 0) scale(${obsScale})`,
    },
    fluid: {
      opacity: obsOpacity,
      transform: `translate3d(${fluidX}%, ${fluidY}%, 0) scale(${obsScale})`,
    },
    caption: {
      opacity: clamp(segment(time, 3450, 3850)) * (1 - clamp(segment(time, 4150, 4550))),
    },
    shell: {
      opacity: clamp(segment(time, 4300, 4900)),
      transform: 'translate3d(8%, 10%, 0)',
    },
    review: {
      opacity: clamp(segment(time, 4450, 5000)) * (1 - clear),
    },
    press: { transform: `scale(${1 - clamp(press) * 0.045})` },
    done: {
      opacity: clamp(doneIn),
      transform: `translateY(${(1 - clamp(doneIn)) * 8}px) scale(${lerp(0.94, 1, clamp(doneIn))})`,
    },
  }
}

function linePose(progress: number) {
  const settled = clamp(progress)
  return {
    opacity: settled,
    transform: `translateY(${(1 - progress) * 14}px)`,
  }
}

function ringPose(time: number) {
  if (time < 1100 || time > 2450) return { opacity: 0, transform: 'scale(0.8)' }
  const wave = 0.5 + 0.5 * Math.sin((time - 1100) / 170)
  return { opacity: 0.28 + wave * 0.5, transform: `scale(${1 + wave * 0.18})` }
}

function phaseOf(time: number) {
  if (time < 900) return 'opening'
  if (time < 2300) return 'recording'
  if (time < 4200) return 'organised'
  if (time < 5500) return 'review'
  return 'confirmed'
}

function segment(time: number, start: number, end: number) {
  if (time <= start) return 0
  if (time >= end) return 1
  return (time - start) / (end - start)
}

function clamp(value: number, min = 0, max = 1) {
  return Math.min(max, Math.max(min, value))
}

function lerp(from: number, to: number, progress: number) {
  return from + (to - from) * progress
}

/** Restrained spring: a short overshoot, then a settle at 1. */
function spring(progress: number) {
  const t = clamp(progress)
  const c = 1.1
  return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
}

function Mic() {
  return (
    <svg className="mic-icon" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <path d="M6.5 11.5a5.5 5.5 0 0 0 11 0" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M12 17v3.2" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  )
}

function Check() {
  return (
    <svg className="check-icon" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="16" r="13" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M9.5 16.5 14 21l8.5-9.5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
