import { useCallback, useEffect, useRef, useState } from 'react'
import { listen, recognitionSupported, speak, stopSpeaking, synthesisSupported, type ListenHandle } from './speech'

export type MicProblem = 'denied' | 'unsupported' | 'missing' | 'failed'

export function useVoice() {
  const [supported, setSupported] = useState(true)
  const [canSpeak, setCanSpeak] = useState(true)
  const [listening, setListening] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [finishing, setFinishing] = useState(false)
  const [interim, setInterim] = useState('')
  const [micError, setMicError] = useState<MicProblem | null>(null)
  const handleRef = useRef<ListenHandle | null>(null)
  const generation = useRef(0)
  const onFinalRef = useRef<(text: string) => void>(() => {})

  useEffect(() => {
    setSupported(recognitionSupported())
    setCanSpeak(synthesisSupported())
    return () => {
      generation.current += 1
      handleRef.current?.stop()
      stopSpeaking()
    }
  }, [])

  const stop = useCallback(() => {
    if (!handleRef.current) {
      generation.current += 1
      setRequesting(false)
      setListening(false)
      setFinishing(false)
      setInterim('')
      return
    }
    setListening(false)
    setRequesting(false)
    setFinishing(true)
    handleRef.current.stop()
  }, [])

  const start = useCallback((lang: string, onFinal: (text: string) => void) => {
    if (!recognitionSupported()) {
      setMicError('unsupported')
      return
    }
    stopSpeaking()
    const id = generation.current + 1
    generation.current = id
    handleRef.current?.stop()
    handleRef.current = null
    onFinalRef.current = onFinal
    setMicError(null)
    setInterim('')
    setFinishing(false)
    setListening(false)
    setRequesting(true)

    void listen({
      lang,
      shouldContinue: () => generation.current === id,
      onInterim: (text) => {
        if (generation.current === id) setInterim(text)
      },
      onFinal: (text) => {
        if (generation.current === id) onFinalRef.current(text)
      },
      onReady: () => {
        if (generation.current !== id) return
        setRequesting(false)
        setListening(true)
      },
      onError: (code) => {
        setMicError(code)
        if (generation.current !== id) return
        setRequesting(false)
        setListening(false)
        setFinishing(false)
      },
      onEnd: () => {
        if (generation.current !== id) return
        handleRef.current = null
        setListening(false)
        setRequesting(false)
        setFinishing(false)
        setInterim('')
      },
    }).then((handle) => {
      if (generation.current !== id) {
        handle.stop()
        return
      }
      handleRef.current = handle
    })
  }, [])

  const speakText = useCallback((text: string) => {
    generation.current += 1
    handleRef.current?.stop()
    handleRef.current = null
    setListening(false)
    setRequesting(false)
    setFinishing(false)
    setInterim('')
    speak(text)
  }, [])

  const clearMicError = useCallback(() => setMicError(null), [])

  return {
    supported,
    canSpeak,
    listening,
    requesting,
    finishing,
    interim,
    micError,
    start,
    stop,
    speakText,
    clearMicError,
  }
}
