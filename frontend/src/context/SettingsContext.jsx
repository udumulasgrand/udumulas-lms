import React, { createContext, useContext, useState, useEffect } from 'react'
import axios from 'axios'

const SettingsContext = createContext({})

export function SettingsProvider({ children }) {
  const [settings, setSettings] = useState({
    hotel_name: "Udumula's Grand",
    hotel_tagline: "Luxury Vacations Rooms and Suites",
    logo_path: "/logo.jpg",
    hotel_phone: "",
    hotel_email: "",
    agent_enabled: "true",
  })

  useEffect(() => {
    axios.get('/api/settings/public')
      .then(res => {
        if (res.data && Object.keys(res.data).length > 0) {
          setSettings(prev => ({ ...prev, ...res.data }))
        }
      })
      .catch(() => {}) // Use defaults if API not yet available
  }, [])

  const refresh = () =>
    axios.get('/api/settings/public')
      .then(res => setSettings(prev => ({ ...prev, ...res.data })))
      .catch(() => {})

  return (
    // Expose under both names so existing call-sites keep working.
    <SettingsContext.Provider value={{ settings, refresh, refreshSettings: refresh }}>
      {children}
    </SettingsContext.Provider>
  )
}

export const useSettings = () => useContext(SettingsContext)
