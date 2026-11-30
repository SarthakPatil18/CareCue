type SpeechAlternative = { transcript: string }
type SpeechResult = SpeechAlternative[] & { isFinal: boolean }
type SpeechResultEvent = { resultIndex: number; results: ArrayLike<SpeechResult> }
type SpeechErrorEvent = { error?: string }

interface BrowserRecognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: ((event: SpeechErrorEvent) => void) | null
  onend: (() => void) | null
  onstart: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type RecognitionCtor = new () => BrowserRecognition

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const host = window as Window & {
    SpeechRecognition?: RecognitionCtor
    webkitSpeechRecognition?: RecognitionCtor
  }
  return host.SpeechRecognition ?? host.webkitSpeechRecognition ?? null
}

export function recognitionSupported(): boolean {
  return recognitionCtor() !== null
}

export function synthesisSupported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

let keepAlive = 0

export function stopSpeaking(): void {
  window.clearInterval(keepAlive)
  keepAlive = 0
  if (typeof window !== 'undefined' && window.speechSynthesis) {
    window.speechSynthesis.cancel()
  }
}

export function speak(text: string): void {
  if (!synthesisSupported() || !text.trim()) return
  stopSpeaking()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'en-IN'
  const done = () => window.clearInterval(keepAlive)
  utterance.onend = done
  utterance.onerror = done
  window.speechSynthesis.speak(utterance)
  keepAlive = window.setInterval(() => {
    if (!window.speechSynthesis.speaking) {
      window.clearInterval(keepAlive)
      return
    }
    window.speechSynthesis.pause()
    window.speechSynthesis.resume()
  }, 10000)
}

export type ListenHandle = { stop: () => void }

type ListenOptions = {
  lang: string
  shouldContinue: () => boolean
  onInterim: (text: string) => void
  onFinal: (text: string) => void
  onReady: () => void
  onError: (code: 'denied' | 'unsupported' | 'missing' | 'failed') => void
  onEnd: () => void
}

export async function listen(options: ListenOptions): Promise<ListenHandle> {
  stopSpeaking()
  const Ctor = recognitionCtor()
  if (!Ctor || !navigator.mediaDevices?.getUserMedia) {
    options.onError('unsupported')
    options.onEnd()
    return { stop() {} }
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    stream.getTracks().forEach((track) => track.stop())
  } catch (error) {
    const name = error instanceof DOMException ? error.name : ''
    const code =
      name === 'NotAllowedError' || name === 'SecurityError'
        ? 'denied'
        : name === 'NotFoundError'
          ? 'missing'
          : 'failed'
    options.onError(code)
    options.onEnd()
    return { stop() {} }
  }

  if (!options.shouldContinue()) {
    options.onEnd()
    return { stop() {} }
  }

  const recognition = new Ctor()
  recognition.lang = options.lang
  recognition.continuous = true
  recognition.interimResults = true
  recognition.onstart = () => options.onReady()
  recognition.onresult = (event) => {
    let interim = ''
    let finalChunk = ''
    for (let index = event.resultIndex; index < event.results.length; index += 1) {
      const result = event.results[index]
      const piece = result[0]?.transcript ?? ''
      if (result.isFinal) finalChunk += piece
      else interim += piece
    }
    if (interim.trim()) options.onInterim(interim.trim())
    if (finalChunk.trim()) options.onFinal(finalChunk.trim())
  }
  recognition.onerror = (event) => {
    const code = event.error ?? ''
    if (code === 'aborted' || code === 'no-speech') return
    options.onError(code === 'not-allowed' ? 'denied' : 'failed')
  }
  recognition.onend = () => options.onEnd()

  try {
    recognition.start()
  } catch {
    options.onError('failed')
    options.onEnd()
    return { stop() {} }
  }

  return {
    stop() {
      try {
        recognition.stop()
      } catch {
        options.onEnd()
      }
    },
  }
}
