import React from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { useAuth } from './lib/auth'
import { Spinner } from './components/ui'
import Login from './screens/Login'
import Register from './screens/Register'
import Dashboard from './screens/Dashboard'
import Projects from './screens/Projects'
import Project from './screens/Project'
import Scans from './screens/Scans'
import ScanProgress from './screens/ScanProgress'
import Findings from './screens/Findings'
import FindingDetail from './screens/FindingDetail'
import Report from './screens/Report'
import Reports from './screens/Reports'
import Status from './screens/Status'
import Settings from './screens/Settings'
import Members from './screens/Members'
import Admin from './screens/Admin'
import AuthCallback from './screens/AuthCallback'
import SystemAssistant from './screens/SystemAssistant'
import SecurityAnalyst from './screens/SecurityAnalyst'

function Protected({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) {
    return (
      <div className="grid h-screen place-items-center">
        <Spinner />
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <>{children}</>
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/auth/callback" element={<AuthCallback />} />
      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/projects" element={<Projects />} />
        <Route path="/projects/:id" element={<Project />} />
        <Route path="/scans" element={<Scans />} />
        <Route path="/scans/:id" element={<ScanProgress />} />
        <Route path="/scans/:id/findings" element={<Findings />} />
        <Route path="/scans/:id/report" element={<Report />} />
        <Route path="/findings" element={<Findings />} />
        <Route path="/findings/:id" element={<FindingDetail />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/status" element={<Status />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/assistant" element={<SystemAssistant />} />
        <Route path="/security-analyst" element={<SecurityAnalyst />} />
        <Route path="/members" element={<Members />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  )
}
