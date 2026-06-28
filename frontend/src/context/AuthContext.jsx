import React, { createContext, useContext, useState, useEffect } from 'react'
import { authAPI } from '../services/api'
import { toast } from 'react-toastify'
import { hasPermission as hasPerm } from '../utils/permissions'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = localStorage.getItem('lms_token')
    const savedUser = localStorage.getItem('lms_user')
    if (token && savedUser) {
      setUser(JSON.parse(savedUser))
      // Verify token + refresh permissions from the server (they may have
      // been changed by an admin since the last login).
      authAPI.getMe()
        .then(res => {
          const fresh = res.data
          setUser(fresh)
          localStorage.setItem('lms_user', JSON.stringify(fresh))
        })
        .catch(() => {
          localStorage.removeItem('lms_token')
          localStorage.removeItem('lms_user')
          setUser(null)
        })
    }
    setLoading(false)
  }, [])

  // Step 1: password. Returns { requires_2fa, otp_mode } when a second
  // factor is needed; otherwise completes the login and returns the user.
  const login = async (username, password) => {
    const res = await authAPI.login({ username, password })
    if (res.data?.requires_2fa) {
      return {
        requires2fa: true,
        otpMode: res.data.otp_mode,
        username,
        smsStatus: res.data.sms_status,
        remoteAccess: !!res.data.remote_access,
        message: res.data.message,
      }
    }
    persistSession(res.data)
    return { requires2fa: false, user: res.data.user }
  }

  // Step 2: verify the SMS OTP or static PIN.
  const verifyOtp = async (username, code) => {
    const res = await authAPI.verifyOtp({ username, code })
    persistSession(res.data)
    return res.data.user
  }

  const persistSession = (data) => {
    localStorage.setItem('lms_token', data.token)
    localStorage.setItem('lms_user', JSON.stringify(data.user))
    setUser(data.user)
  }

  const logout = () => {
    authAPI.logout().catch(() => {})
    localStorage.removeItem('lms_token')
    localStorage.removeItem('lms_user')
    setUser(null)
    toast.info('Logged out successfully')
  }

  const isAdmin = user?.role === 'admin'
  const can = (permission) => hasPerm(user, permission)

  return (
    <AuthContext.Provider value={{ user, login, verifyOtp, logout, loading, isAdmin, can }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
