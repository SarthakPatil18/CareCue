import { motion, useReducedMotion } from 'motion/react'
import { BackgroundCubesGrid } from '@/components/ui/background-cubes-grid'
import { TextLink } from './TextLink'

const EASE_OUT = [0.215, 0.61, 0.355, 1] as const

export function BackgroundCubesGridDemo() {
  const reduceMotion = useReducedMotion()
  const fadeUp = (delay: number) => ({
    initial: reduceMotion ? false : { opacity: 0, y: 10 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.7, ease: EASE_OUT, delay },
  })

  return (
    <section
      className="cube-entry relative isolate flex w-full items-center justify-center overflow-hidden px-5 py-24 sm:px-8"
      aria-labelledby="cube-heading"
    >
      <BackgroundCubesGrid className="-z-10" />
      <div className="pointer-events-none relative z-10 mx-auto flex max-w-[40rem] flex-col items-center text-center">
        <motion.h2 id="cube-heading" {...fadeUp(0.15)} className="cube-title">
          A clearer handover starts with your voice.
        </motion.h2>
        <motion.p {...fadeUp(0.7)} className="lede cube-lede">
          Speak an update. Review the details. Help the next caregiver start informed.
        </motion.p>
        <motion.div {...fadeUp(0.8)} className="pointer-events-auto">
          <TextLink id="enter-bottom" className="pill pill-primary" to="/app">
            Enter SaathNote
            <span aria-hidden="true">↗</span>
          </TextLink>
        </motion.div>
      </div>
    </section>
  )
}
