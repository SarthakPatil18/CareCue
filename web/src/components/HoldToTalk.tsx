type HoldToTalkProps = {
  label: string
  listening: boolean
  disabled?: boolean
  onStart: () => void
  onStop: () => void
}

export function HoldToTalk({ label, listening, disabled = false, onStart, onStop }: HoldToTalkProps) {
  return (
    <button
      type="button"
      className={listening ? 'pill pill-primary hold is-live' : 'pill pill-primary hold'}
      disabled={disabled}
      aria-pressed={listening}
      onPointerDown={(event) => {
        if (disabled || event.button !== 0) return
        event.currentTarget.setPointerCapture(event.pointerId)
        onStart()
      }}
      onPointerUp={() => onStop()}
      onPointerCancel={() => onStop()}
      onContextMenu={(event) => event.preventDefault()}
      onKeyDown={(event) => {
        if (disabled) return
        if ((event.key === ' ' || event.key === 'Enter') && !event.repeat) {
          event.preventDefault()
          onStart()
        }
      }}
      onKeyUp={(event) => {
        if (event.key === ' ' || event.key === 'Enter') {
          event.preventDefault()
          onStop()
        }
      }}
      onBlur={() => {
        if (listening) onStop()
      }}
    >
      <MicMark />
      <span>{listening ? 'Release to finish' : label}</span>
    </button>
  )
}

function MicMark() {
  return (
    <svg className="mic-mark" viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M12 3.5a2.75 2.75 0 0 0-2.75 2.75v5.5a2.75 2.75 0 0 0 5.5 0v-5.5A2.75 2.75 0 0 0 12 3.5Z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <path
        d="M7 11.5a5 5 0 0 0 10 0M12 16.5V20"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  )
}
