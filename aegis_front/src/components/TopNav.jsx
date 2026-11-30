import { useEffect, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Link, useLocation } from 'react-router-dom'
import { Shield, Menu, X } from 'lucide-react'
import { getHealth } from '../utils/api'

const NAV_LINKS = [
  { label: 'DASHBOARD', to: '/' },
  { label: 'CAPTURE',   to: '/capture' },
  { label: 'EVIDENCE',  to: '/evidence' },
  { label: 'ANALYSIS',  to: '/analysis' },
  { label: 'VERIFY',    to: '/verify' },
]

const STATUS = {
  checking: { label: 'CONNECTING',   color: 'rgba(255,255,255,0.67)' },
  ok:       { label: 'SYSTEM ONLINE', color: '#00ffb4' },
  degraded: { label: 'MODELS OFFLINE', color: '#f59e0b' },
  offline:  { label: 'API OFFLINE',  color: '#ff4d4d' },
}

// Polls GET /health so the badge reflects the real backend, not a constant.
function useApiStatus(intervalMs = 30000) {
  const [state, setState] = useState({ status: 'checking', offlineModels: [] })
  useEffect(() => {
    let alive = true
    let ctrl
    const check = async () => {
      ctrl?.abort()
      ctrl = new AbortController()
      try {
        const h = await getHealth(ctrl.signal)
        const offlineModels = Object.entries(h.models || {}).filter(([, up]) => !up).map(([k]) => k)
        if (alive) setState({ status: h.status === 'ok' ? 'ok' : 'degraded', offlineModels })
      } catch (e) {
        if (alive && e.name !== 'AbortError') setState({ status: 'offline', offlineModels: [] })
      }
    }
    check()
    const id = setInterval(check, intervalMs)
    return () => { alive = false; clearInterval(id); ctrl?.abort() }
  }, [intervalMs])
  return state
}

function StatusBadge({ status, offlineModels }) {
  const s = STATUS[status]
  const title = status === 'degraded' ? `Offline modules: ${offlineModels.join(', ')}` : s.label
  return (
    <div className="flex items-center gap-2" role="status" aria-live="polite" title={title}
      style={{ fontFamily: 'Space Mono, monospace', fontSize: 10, letterSpacing: 1, color: s.color }}>
      <span className="relative flex w-2 h-2" aria-hidden="true">
        {status === 'ok' && <span className="absolute inline-flex w-full h-full rounded-full opacity-60 animate-ping" style={{ background: s.color }} />}
        <span className="relative inline-flex w-2 h-2 rounded-full" style={{ background: s.color }} />
      </span>
      <span className="hidden sm:inline">{s.label}</span>
      <span className="sr-only sm:hidden">{s.label}</span>
    </div>
  )
}

export default function TopNav() {
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const api = useApiStatus()
  const toggleRef = useRef(null)

  // Close the mobile menu on navigation and on Escape (returning focus to the toggle).
  useEffect(() => { setOpen(false) }, [pathname])
  useEffect(() => {
    if (!open) return
    const onKey = e => { if (e.key === 'Escape') { setOpen(false); toggleRef.current?.focus() } }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  const linkStyle = isActive => ({
    color: isActive ? '#00ffb4' : 'rgba(255,255,255,0.7)',
    background: isActive ? 'rgba(0,255,180,0.08)' : 'transparent',
  })

  return (
    <motion.header
      initial={{ y: -60, opacity: 0 }}
      animate={{ y: 0,   opacity: 1 }}
      transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
      className="fixed top-0 left-0 right-0 z-50"
      style={{
        background: 'rgba(4,8,15,0.92)',
        backdropFilter: 'blur(20px)',
        borderBottom: '1px solid rgba(0,255,180,0.07)',
      }}
    >
      <div className="flex items-center justify-between gap-3 px-4 md:px-8 h-14">
        <Link to="/" className="flex items-center gap-2 sm:gap-3 min-w-0" style={{ textDecoration: 'none' }} aria-label="Aegis Forensics — dashboard">
          <Shield size={19} style={{ color: '#00ffb4' }} strokeWidth={1.5} aria-hidden="true" />
          <span className="font-display font-extrabold tracking-[0.2em] text-sm" style={{ color: '#00ffb4' }}>AEGIS</span>
          <span className="hidden sm:inline font-display text-sm" style={{ color: 'rgba(255,255,255,0.62)' }} aria-hidden="true">·</span>
          <span className="hidden sm:inline font-display font-bold tracking-[0.2em] text-sm" style={{ color: 'rgba(255,255,255,0.7)' }}>FORENSICS</span>
        </Link>

        <nav className="hidden md:flex items-center gap-1" aria-label="Primary">
          {NAV_LINKS.map(link => {
            const isActive = pathname === link.to
            return (
              <Link key={link.to} to={link.to} aria-current={isActive ? 'page' : undefined}
                className="block px-3 lg:px-4 py-1.5 rounded-md font-mono-cus text-[11px] tracking-[1.5px] transition-colors hover:text-white"
                style={{ ...linkStyle(isActive), textDecoration: 'none' }}>
                {link.label}
              </Link>
            )
          })}
        </nav>

        <div className="flex items-center gap-3">
          <StatusBadge {...api} />
          <button
            ref={toggleRef}
            type="button"
            className="md:hidden flex items-center justify-center w-11 h-11 -mr-2 rounded-lg"
            style={{ color: '#00ffb4' }}
            aria-label={open ? 'Close menu' : 'Open menu'}
            aria-expanded={open}
            aria-controls="mobile-nav"
            onClick={() => setOpen(o => !o)}
          >
            {open ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {open && (
          <motion.nav
            id="mobile-nav"
            aria-label="Primary"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="md:hidden overflow-hidden"
            style={{ borderTop: '1px solid rgba(255,255,255,0.06)' }}
          >
            <ul className="flex flex-col p-2">
              {NAV_LINKS.map(link => {
                const isActive = pathname === link.to
                return (
                  <li key={link.to}>
                    <Link to={link.to} aria-current={isActive ? 'page' : undefined}
                      className="flex items-center min-h-[44px] px-4 rounded-lg font-mono-cus text-xs tracking-[2px]"
                      style={{ ...linkStyle(isActive), textDecoration: 'none' }}>
                      {link.label}
                    </Link>
                  </li>
                )
              })}
            </ul>
          </motion.nav>
        )}
      </AnimatePresence>
    </motion.header>
  )
}
