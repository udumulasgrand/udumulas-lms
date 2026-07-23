import React, { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { useSettings } from '../context/SettingsContext'
import { toast } from 'react-toastify'
import { Eye, EyeOff, Lock, User, KeyRound, ArrowLeft, ShieldCheck } from 'lucide-react'

export default function Login() {
  const { login, verifyOtp } = useAuth()
  const { settings } = useSettings()
  const [form, setForm] = useState({ username: '', password: '' })
  const [showPass, setShowPass] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Two-factor state
  const [stage, setStage] = useState('credentials') // 'credentials' | '2fa'
  const [otpMode, setOtpMode] = useState(null)        // 'sms' | 'pin'
  const [code, setCode] = useState('')
  const [remoteAccess, setRemoteAccess] = useState(false)

  const logoSrc = settings.logo_path?.startsWith('/uploads')
    ? settings.logo_path : '/logo.jpg'

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!form.username || !form.password) {
      setError('Please enter username and password')
      return
    }
    setLoading(true)
    setError('')
    try {
      const result = await login(form.username, form.password)
      if (result.requires2fa) {
        setOtpMode(result.otpMode)
        setRemoteAccess(!!result.remoteAccess)
        setStage('2fa')
        if (result.otpMode === 'sms') {
          if (result.smsStatus === 'sent') {
            toast.info('A login code was sent to the admin phone.')
          } else {
            toast.warning('SMS could not be sent. Ask the admin to check the login code in the Alerts log / SMS settings.')
          }
        }
      } else {
        toast.success('Welcome back!')
      }
    } catch (err) {
      let msg
      if (err.response) {
        // Server responded with an error status — show its message
        // (e.g. "Invalid username or password", "Account locked...").
        msg = err.response.data?.detail
          || `Login failed (server error ${err.response.status}).`
      } else if (err.request) {
        // Request was made but no response — network / CORS / server down.
        msg = 'Cannot reach the server. Check your connection or try again shortly.'
      } else {
        msg = err.message || 'Login failed. Please try again.'
      }
      setError(typeof msg === 'string' ? msg : 'Login failed. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  const handleVerify = async (e) => {
    e.preventDefault()
    if (!code) {
      setError(otpMode === 'pin' ? 'Enter your PIN' : 'Enter the login code')
      return
    }
    setLoading(true)
    setError('')
    try {
      await verifyOtp(form.username, code)
      toast.success('Welcome back!')
    } catch (err) {
      const msg = err.response?.data?.detail || 'Verification failed.'
      setError(typeof msg === 'string' ? msg : 'Verification failed.')
    } finally {
      setLoading(false)
    }
  }

  const backToCredentials = () => {
    setStage('credentials')
    setCode('')
    setError('')
    setOtpMode(null)
    setRemoteAccess(false)
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-navy via-navy-light to-[#1a3a5c] flex items-center justify-center p-4">
      <div className="absolute inset-0 opacity-5">
        <div className="absolute inset-0" style={{
          backgroundImage: 'repeating-linear-gradient(45deg, #C9A84C 0, #C9A84C 1px, transparent 0, transparent 50%)',
          backgroundSize: '20px 20px'
        }} />
      </div>

      <div className="relative w-full max-w-md">
        <div className="bg-white/10 backdrop-blur-md rounded-2xl p-5 sm:p-8 shadow-2xl border border-white/20">
          <div className="text-center mb-8">
            <img
              src={logoSrc}
              alt={settings.hotel_name}
              className="w-24 h-24 rounded-full object-cover mx-auto mb-4 ring-4 ring-gold shadow-lg"
              onError={e => { e.target.src = '/logo.jpg' }}
            />
            <h1 className="font-display text-3xl font-bold text-gold">
              {settings.hotel_name}
            </h1>
            <p className="text-white/60 text-sm mt-1">{settings.hotel_tagline}</p>
            <div className="mt-4 h-px bg-gradient-to-r from-transparent via-gold/50 to-transparent" />
          </div>

          {stage === 'credentials' ? (
            <>
              <h2 className="text-white font-semibold text-lg text-center mb-6">
                Lodge Management System
              </h2>
              <form onSubmit={handleSubmit} className="space-y-4">
                {error && (
                  <div className="bg-red-500/20 border border-red-400/30 text-red-200 rounded-lg px-4 py-3 text-sm">
                    {error}
                  </div>
                )}
                <div className="relative">
                  <User size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
                  <input
                    type="text" placeholder="Username" value={form.username}
                    onChange={e => setForm({ ...form, username: e.target.value })}
                    className="w-full bg-white/10 border border-white/20 text-white placeholder-white/40 rounded-lg pl-10 pr-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-gold/50 focus:border-gold/50"
                  />
                </div>
                <div className="relative">
                  <Lock size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
                  <input
                    type={showPass ? 'text' : 'password'} placeholder="Password" value={form.password}
                    onChange={e => setForm({ ...form, password: e.target.value })}
                    className="w-full bg-white/10 border border-white/20 text-white placeholder-white/40 rounded-lg pl-10 pr-10 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-gold/50 focus:border-gold/50"
                  />
                  <button type="button" onClick={() => setShowPass(!showPass)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-white/40 hover:text-white">
                    {showPass ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
                <button type="submit" disabled={loading}
                  className="w-full bg-gold hover:bg-gold-dark text-white font-semibold py-3 rounded-lg transition-all duration-200 shadow-lg disabled:opacity-50 disabled:cursor-not-allowed mt-2">
                  {loading ? (
                    <span className="flex items-center justify-center gap-2">
                      <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                      Signing in...
                    </span>
                  ) : 'Sign In'}
                </button>
              </form>
              <p className="text-white/30 text-xs text-center mt-6">
                Default: admin / Admin@1234
              </p>
            </>
          ) : (
            <>
              <div className="text-center mb-6">
                <div className="w-12 h-12 rounded-full bg-gold/20 flex items-center justify-center mx-auto mb-3">
                  {otpMode === 'pin'
                    ? <KeyRound size={22} className="text-gold" />
                    : <ShieldCheck size={22} className="text-gold" />}
                </div>
                <h2 className="text-white font-semibold text-lg">
                  {otpMode === 'pin' ? 'Enter your PIN' : 'Two-factor verification'}
                </h2>
                <p className="text-white/50 text-xs mt-1">
                  {otpMode === 'pin'
                    ? 'Enter the static PIN set by your administrator.'
                    : 'A 6-digit code was sent to the admin phone. Ask the admin for it.'}
                </p>
              </div>
              {remoteAccess && (
                <div className="mb-4 rounded-xl border border-amber-300/40 bg-amber-400/10 px-4 py-3 text-xs text-amber-100">
                  Outside-lodge staff access detected. Extra verification is required to protect guest and payment records.
                </div>
              )}
              <form onSubmit={handleVerify} className="space-y-4">
                {error && (
                  <div className="bg-red-500/20 border border-red-400/30 text-red-200 rounded-lg px-4 py-3 text-sm">
                    {error}
                  </div>
                )}
                <div className="relative">
                  <KeyRound size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
                  <input
                    type="text" inputMode="numeric" autoFocus
                    placeholder={otpMode === 'pin' ? 'PIN' : '6-digit code'}
                    value={code}
                    onChange={e => setCode(e.target.value.replace(/\D/g, ''))}
                    maxLength={otpMode === 'pin' ? 8 : 6}
                    className="w-full bg-white/10 border border-white/20 text-white placeholder-white/40 rounded-lg pl-10 pr-4 py-3 text-sm tracking-[0.3em] text-center focus:outline-none focus:ring-2 focus:ring-gold/50 focus:border-gold/50"
                  />
                </div>
                <button type="submit" disabled={loading}
                  className="w-full bg-gold hover:bg-gold-dark text-white font-semibold py-3 rounded-lg transition-all duration-200 shadow-lg disabled:opacity-50 mt-2">
                  {loading ? (
                    <span className="flex items-center justify-center gap-2">
                      <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                      Verifying...
                    </span>
                  ) : 'Verify & Sign In'}
                </button>
                <button type="button" onClick={backToCredentials}
                  className="w-full flex items-center justify-center gap-1.5 text-white/50 hover:text-white text-xs py-2">
                  <ArrowLeft size={14} /> Back to login
                </button>
              </form>
            </>
          )}
        </div>

        <p className="text-white/20 text-xs text-center mt-4">
          © {new Date().getFullYear()} {settings.hotel_name} · Lodge Management System
        </p>
      </div>
    </div>
  )
}
