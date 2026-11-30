import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { HandoverSequence } from '../components/HandoverSequence'
import { ProductPreview } from '../components/ProductPreview'
import { TextLink } from '../components/TextLink'

const BackgroundCubesGridDemo = lazy(() =>
  import('../components/background-cubes-grid-demo').then((module) => ({
    default: module.BackgroundCubesGridDemo,
  })),
)

function WhenNear({ children, className }: { children: ReactNode; className: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [show, setShow] = useState(false)

  useEffect(() => {
    const node = ref.current
    if (!node) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) setShow(true)
      },
      { rootMargin: '280px' },
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  return (
    <div ref={ref} className={className}>
      {show ? <Suspense fallback={null}>{children}</Suspense> : null}
    </div>
  )
}

export function Landing() {
  return (
    <main className="landing">
      <div className="landing-screen">
        <p className="identity">SaathNote</p>
        <div className="landing-hero">
          <section className="landing-copy">
            <h1 className="display">
              A better handover.
              <br />
              A calmer next shift.
            </h1>
            <p className="lede">Speak your care update. Let the next caregiver start informed.</p>
            <TextLink id="enter" className="pill pill-primary" to="/app">
              Enter SaathNote
              <span aria-hidden="true">↗</span>
            </TextLink>
          </section>
          <HandoverSequence />
        </div>
        <section className="shift-steps" aria-labelledby="shift-steps-title">
          <h2 id="shift-steps-title" className="band-title">
            Three steps. Then the next caregiver can start.
          </h2>
          <ol>
            <li>
              <span>01</span>
              <h3>Speak it</h3>
              <p>Hold to talk, or type the update. A finished phrase stays with the patient you selected.</p>
            </li>
            <li>
              <span>02</span>
              <h3>See it sorted</h3>
              <p>Meals, fluids, rest, bathroom, and mobility land in their own places. Unclear lines stay open.</p>
            </li>
            <li>
              <span>03</span>
              <h3>Confirm it</h3>
              <p>Nothing is saved until you confirm this revision. The next caregiver reads that saved handover.</p>
            </li>
          </ol>
        </section>
        <p className="hero-mark" aria-hidden="true">
          SaathNote
        </p>
      </div>
      <div className="preview-reserve">
        <ProductPreview />
        <section className="section-board" aria-labelledby="sections-title">
          <h2 id="sections-title" className="band-title">
            The sections a spoken note can fill
          </h2>
          <ul>
            <li>
              <h3>Food / Meals</h3>
              <p>What was eaten, including a meal that was finished.</p>
            </li>
            <li>
              <h3>Fluids</h3>
              <p>What was drunk. An amount appears only if it was spoken.</p>
            </li>
            <li>
              <h3>Rest / Sleep</h3>
              <p>Rest through the shift.</p>
            </li>
            <li>
              <h3>Bathroom</h3>
              <p>A visit, and a count when one was said.</p>
            </li>
            <li>
              <h3>Mobility</h3>
              <p>Walking, standing, or help to move.</p>
            </li>
            <li>
              <h3>Other</h3>
              <p>A detail that does not belong in the sections above.</p>
            </li>
          </ul>
          <p className="band-note">English, Hindi, or Marathi, one language at a time. Questions and later instructions are not recorded as intake.</p>
        </section>
      </div>
      <WhenNear className="cube-reserve">
        <BackgroundCubesGridDemo />
      </WhenNear>
    </main>
  )
}
