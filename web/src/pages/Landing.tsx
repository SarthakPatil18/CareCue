import { Tiles } from '../components/Tiles'
import { TextLink } from '../components/TextLink'

export function Landing() {
  return (
    <main className="landing">
      <Tiles />
      <p className="identity">SaathNote</p>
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
      <p className="hero-mark" aria-hidden="true">
        SaathNote
      </p>
    </main>
  )
}
