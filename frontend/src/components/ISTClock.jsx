import React, { useState, useEffect } from 'react'
import { Clock } from 'lucide-react'

/**
 * Live IST (Asia/Kolkata) clock. Ticks every second. Isolated in its own
 * component so the per-second re-render doesn't touch the rest of the page.
 *
 * Props:
 *   variant: 'dark'  → for use on dark backgrounds (e.g. navy header)
 *            'light' → for use on light backgrounds (e.g. top bar)
 *   showDate: also render the full weekday/date line (default true)
 */
export default function ISTClock({ variant = 'dark', showDate = true, className = '' }) {
  const [now, setNow] = useState(new Date())

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])

  // Force Asia/Kolkata regardless of the device/browser timezone, so the
  // displayed time is always IST for the lodge.
  const opts = { timeZone: 'Asia/Kolkata' }
  const timeStr = now.toLocaleTimeString('en-IN', {
    ...opts, hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true,
  })
  const dateStr = now.toLocaleDateString('en-IN', {
    ...opts, weekday: 'long', year: 'numeric', month: 'long', day: 'numeric',
  })

  const isDark = variant === 'dark'
  const dateColor = isDark ? 'text-white' : 'text-slate-800'
  const timeColor = isDark ? 'text-gold' : 'text-amber-600'
  const subColor = isDark ? 'text-gold/70' : 'text-slate-400'

  return (
    <div className={`text-right ${className}`}>
      {showDate && (
        <p className={`text-sm sm:text-lg font-semibold ${dateColor}`}>{dateStr}</p>
      )}
      <p className={`flex items-center justify-end gap-1.5 font-display font-bold tabular-nums ${timeColor} ${showDate ? 'text-xl sm:text-2xl mt-0.5' : 'text-base'}`}>
        <Clock size={showDate ? 18 : 14} className="opacity-80" />
        {timeStr}
        <span className={`text-[10px] font-semibold ${subColor} ml-0.5`}>IST</span>
      </p>
    </div>
  )
}
