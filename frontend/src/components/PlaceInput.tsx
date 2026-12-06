import { useEffect, useId, useRef, useState } from 'react'
import { searchPlaces } from '../api'
import type { Place } from '../types'

interface Props {
  label: string
  value: Place | null
  onChange: (place: Place | null) => void
  disabled?: boolean
}

/** US place autocomplete. The value is only set when the user picks a suggestion, so coordinates are always known. */
export function PlaceInput({ label, value, onChange, disabled }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [options, setOptions] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [state, setState] = useState<'idle' | 'loading' | 'error' | 'empty'>('idle')
  const latest = useRef(0)

  // Debounced search; a newer keystroke cancels the previous request.
  useEffect(() => {
    const q = text.trim()
    if (value || q.length < 3) {
      setOptions([])
      setState('idle')
      return
    }
    const controller = new AbortController()
    const request = ++latest.current
    const timer = setTimeout(async () => {
      setState('loading')
      try {
        const places = await searchPlaces(q, controller.signal)
        if (request !== latest.current) return
        setOptions(places)
        setState(places.length ? 'idle' : 'empty')
        setActive(-1)
        setOpen(true)
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setState('error')
        setOptions([])
      }
    }, 300)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [text, value])

  function pick(place: Place) {
    setText(place.label)
    setOpen(false)
    setOptions([])
    onChange(place)
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (!open || !options.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => (a + 1) % options.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => (a <= 0 ? options.length - 1 : a - 1))
    } else if (e.key === 'Enter' && active >= 0) {
      e.preventDefault()
      pick(options[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="combo">
        <input
          id={id}
          type="text"
          value={text}
          disabled={disabled}
          placeholder="City or address in the USA"
          autoComplete="off"
          role="combobox"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          onChange={(e) => {
            setText(e.target.value)
            if (value) onChange(null) // editing the text throws away the chosen place
          }}
          onFocus={() => options.length && setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          onKeyDown={onKeyDown}
        />
        {value && <span className="check" title="Place selected">✓</span>}
        {open && (options.length > 0 || state === 'empty' || state === 'error') && (
          <ul id={`${id}-list`} className="options" role="listbox">
            {options.map((o, i) => (
              <li
                key={`${o.lat},${o.lng}`}
                role="option"
                aria-selected={i === active}
                className={i === active ? 'active' : ''}
                onMouseDown={() => pick(o)}
              >
                {o.label}
              </li>
            ))}
            {state === 'empty' && <li className="note">No US places match “{text.trim()}”.</li>}
            {state === 'error' && <li className="note">Place search is unavailable right now. Try again in a moment.</li>}
          </ul>
        )}
      </div>
      {state === 'loading' && <span className="hint">Searching…</span>}
    </div>
  )
}
