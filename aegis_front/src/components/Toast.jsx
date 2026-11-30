import { createContext, useCallback, useContext, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react'

// Non-blocking replacement for window.alert(), styled to match the HUD theme.
//   const toast = useToast()
//   toast.error('Analysis failed', 'Backend unreachable')

const VARIANTS = {
  error:   { icon: XCircle,       color: '#ff4d4d', bg: 'rgba(255,77,77,0.08)',  border: 'rgba(255,77,77,0.35)'  },
  warning: { icon: AlertTriangle, color: '#f59e0b', bg: 'rgba(245,158,11,0.08)', border: 'rgba(245,158,11,0.35)' },
  success: { icon: CheckCircle2,  color: '#00ffb4', bg: 'rgba(0,255,180,0.08)',  border: 'rgba(0,255,180,0.35)'  },
  info:    { icon: Info,          color: '#a855f7', bg: 'rgba(168,85,247,0.08)', border: 'rgba(168,85,247,0.35)' },
}

const ToastContext = createContext(null)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const nextId = useRef(0)

  const dismiss = useCallback((id) => {
    setToasts(ts => ts.filter(t => t.id !== id))
  }, [])

  const show = useCallback((variant, title, detail, duration = 5000) => {
    const id = ++nextId.current
    setToasts(ts => [...ts.slice(-3), { id, variant, title, detail }])  // keep at most 4 on screen
    if (duration) setTimeout(() => dismiss(id), duration)
    return id
  }, [dismiss])

  const api = useRef(null)
  if (!api.current) {
    api.current = {
      error:   (title, detail, ms) => show('error',   title, detail, ms ?? 7000),
      warning: (title, detail, ms) => show('warning', title, detail, ms),
      success: (title, detail, ms) => show('success', title, detail, ms),
      info:    (title, detail, ms) => show('info',    title, detail, ms),
      dismiss,
    }
  }

  return (
    <ToastContext.Provider value={api.current}>
      {children}
      <div
        aria-live="polite"
        className="fixed z-[10000] flex flex-col gap-2 pointer-events-none"
        style={{ top: 72, right: 16, left: 16, alignItems: 'flex-end' }}
      >
        <AnimatePresence initial={false}>
          {toasts.map(t => {
            const v = VARIANTS[t.variant] || VARIANTS.info
            const Icon = v.icon
            return (
              <motion.div
                key={t.id}
                layout
                role={t.variant === 'error' ? 'alert' : 'status'}
                initial={{ opacity: 0, x: 24, scale: 0.98 }}
                animate={{ opacity: 1, x: 0, scale: 1 }}
                exit={{ opacity: 0, x: 24, transition: { duration: 0.15 } }}
                transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
                className="pointer-events-auto flex items-start gap-3 rounded-xl px-4 py-3 w-full"
                style={{ maxWidth: 380, background: `linear-gradient(${v.bg}, ${v.bg}), #080d18`, border: `1px solid ${v.border}`, backdropFilter: 'blur(12px)', boxShadow: '0 12px 32px rgba(0,0,0,0.45)' }}
              >
                <Icon size={16} style={{ color: v.color, flexShrink: 0, marginTop: 1 }} aria-hidden="true" />
                <div className="flex-1 min-w-0">
                  <p className="font-mono-cus text-[11px] tracking-[1.5px] font-bold" style={{ color: v.color }}>{t.title}</p>
                  {t.detail && (
                    <p className="font-display text-xs mt-1 break-words" style={{ color: 'rgba(255,255,255,0.7)' }}>{t.detail}</p>
                  )}
                </div>
                <button
                  onClick={() => dismiss(t.id)}
                  aria-label="Dismiss notification"
                  className="shrink-0 rounded p-0.5 transition-opacity opacity-50 hover:opacity-100"
                  style={{ color: 'rgba(255,255,255,0.8)' }}
                >
                  <X size={14} />
                </button>
              </motion.div>
            )
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx
}
