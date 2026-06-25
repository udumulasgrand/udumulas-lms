import React from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ToastContainer } from 'react-toastify'
import 'react-toastify/dist/ReactToastify.css'

import { AuthProvider, useAuth } from './context/AuthContext'
import { SettingsProvider } from './context/SettingsContext'

import Layout from './components/Layout/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Rooms from './pages/Rooms'
import Customers from './pages/Customers'
import Checkins from './pages/Checkins'
import Alerts from './pages/Alerts'
import Reports from './pages/Reports'
import Import from './pages/Import'
import Users from './pages/Users'
import Settings from './pages/Settings'
import Bookings from './pages/Bookings'
import Agencies from './pages/Agencies'

function ProtectedRoute({ children, adminOnly = false, perm = null }) {
  const { user, loading, can } = useAuth()
  if (loading) return (
    <div className="flex items-center justify-center min-h-screen bg-[#FDF8EE]">
      <div className="text-center">
        <div className="w-16 h-16 border-4 border-navy border-t-gold rounded-full animate-spin mx-auto mb-4"/>
        <p className="text-navy font-display text-lg">Loading...</p>
      </div>
    </div>
  )
  if (!user) return <Navigate to="/login" replace />
  if (adminOnly && user.role !== 'admin') return <Navigate to="/dashboard" replace />
  if (perm && !can(perm)) return <Navigate to="/dashboard" replace />
  return children
}

function AppRoutes() {
  const { user } = useAuth()
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/dashboard" /> : <Login />} />
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/rooms" element={<ProtectedRoute perm="rooms.read"><Rooms /></ProtectedRoute>} />
        <Route path="/customers" element={<ProtectedRoute perm="customers.read"><Customers /></ProtectedRoute>} />
        <Route path="/checkins" element={<ProtectedRoute perm="checkins.read"><Checkins /></ProtectedRoute>} />
        <Route path="/bookings" element={<ProtectedRoute perm="bookings.read"><Bookings /></ProtectedRoute>} />
        <Route path="/agencies" element={<ProtectedRoute adminOnly><Agencies /></ProtectedRoute>} />
        <Route path="/alerts" element={<ProtectedRoute perm="alerts.read"><Alerts /></ProtectedRoute>} />
        <Route path="/reports" element={<ProtectedRoute perm="reports.view"><Reports /></ProtectedRoute>} />
        <Route path="/import" element={<ProtectedRoute adminOnly><Import /></ProtectedRoute>} />
        <Route path="/users" element={<ProtectedRoute adminOnly><Users /></ProtectedRoute>} />
        <Route path="/settings" element={<ProtectedRoute adminOnly><Settings /></ProtectedRoute>} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
        <SettingsProvider>
          <AppRoutes />
          <ToastContainer
            position="bottom-right"
            autoClose={4000}
            hideProgressBar={false}
            newestOnTop
            closeOnClick
            pauseOnFocusLoss
            pauseOnHover
            theme="colored"
            limit={4}
          />
        </SettingsProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}
