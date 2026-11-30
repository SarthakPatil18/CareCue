import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { HandoverSequence } from '../components/HandoverSequence'
import { TextLink } from '../components/TextLink'

const ProductPreview = lazy(() =>
  import('../components/ProductPreview').then((module) => ({ default: module.ProductPreview })),
)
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
        <p className="hero-mark" aria-hidden="true">
          SaathNote
        </p>
      </div>
      <WhenNear className="preview-reserve">
        <ProductPreview />
      </WhenNear>
      <WhenNear className="cube-reserve">
        <BackgroundCubesGridDemo />
      </WhenNear>
    </main>
  )
}
