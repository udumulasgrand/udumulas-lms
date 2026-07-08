/**
 * Cross-browser "copy to clipboard".
 *
 * navigator.clipboard only exists in secure contexts (HTTPS / localhost) and
 * is missing entirely on older tablet browsers. On a plain-HTTP EC2
 * deployment the old code (`navigator.clipboard.writeText(...)`) threw a
 * TypeError and the button silently did nothing. This helper tries the
 * async API first and falls back to the legacy textarea + execCommand path.
 *
 * @param {string} text
 * @returns {Promise<boolean>} true if the copy succeeded
 */
export async function copyText(text) {
  const value = String(text ?? '')
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(value)
      return true
    } catch {
      /* fall through to legacy path */
    }
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = value
    ta.setAttribute('readonly', '')
    // Keep it on-screen but invisible; iOS refuses to copy from
    // display:none / off-screen elements.
    ta.style.position = 'fixed'
    ta.style.top = '0'
    ta.style.left = '0'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.focus()
    ta.select()
    ta.setSelectionRange(0, value.length) // iOS needs an explicit range
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch {
    return false
  }
}
