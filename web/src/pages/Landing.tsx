import { HandoverSequence } from '../components/HandoverSequence'
import { TextLink } from '../components/TextLink'

export function Landing() {
  return (
    <main className="landing">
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
    </main>
  )
}
