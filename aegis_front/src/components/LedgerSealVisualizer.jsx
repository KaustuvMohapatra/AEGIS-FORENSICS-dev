import { useEffect, useState } from 'react'
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion'
import { Camera, Hash, ShieldCheck, HardDrive, Database, Link2, Check } from 'lucide-react'

const STEP_DELAY = 700  // ms between steps while animating

const short = (h, n = 8) => (h ? `${h.slice(0, n)}…${h.slice(-4)}` : null)

// What actually happens when evidence is sealed (see api/uploads.py and api/ledger.py).
// Real values are shown when the caller has them; otherwise a description.
function buildSteps({ hash, transitVerified, ledgerId, rowHash }) {
  return [
    { id: 'capture', Icon: Camera,      label: 'Evidence Captured', sub: 'Photo · GPS · time' },
    { id: 'hash',    Icon: Hash,        label: 'SHA-256 Computed',  sub: short(hash) || 'On this device' },
    { id: 'transit', Icon: ShieldCheck, label: 'Upload Checked',
      sub: transitVerified === true ? 'Hashes match' : transitVerified === false ? 'Not checked' : 'Server re-hashes' },
    { id: 'store',   Icon: HardDrive,   label: 'Stored by Hash',    sub: 'Write-once file' },
    { id: 'ledger',  Icon: Database,    label: 'Ledger Entry',      sub: ledgerId != null ? `Record #${ledgerId}` : 'Who · when · where' },
    { id: 'chain',   Icon: Link2,       label: 'Chained Seal',      sub: short(rowHash) || 'Linked to previous' },
  ]
}

// Animated walk-through of the sealing pipeline. This is a hash-chained SQLite
// ledger, not a blockchain: it makes tampering detectable, it does not make it
// impossible.
export default function LedgerSealVisualizer({
  autoPlay = true, hash = null, transitVerified = null, ledgerId = null, rowHash = null,
}) {
  const steps = buildSteps({ hash, transitVerified, ledgerId, rowHash })
  const reduceMotion = useReducedMotion()
  const [activeStep, setActiveStep] = useState(autoPlay && !reduceMotion ? -1 : steps.length - 1)
  const [done, setDone] = useState(!autoPlay || reduceMotion)

  useEffect(() => {
    if (!autoPlay || reduceMotion) { setActiveStep(steps.length - 1); setDone(true); return }
    setActiveStep(-1)
    setDone(false)
    const timers = []
    steps.forEach((_, i) => timers.push(setTimeout(() => setActiveStep(i), 400 + i * STEP_DELAY)))
    timers.push(setTimeout(() => setDone(true), 400 + steps.length * STEP_DELAY))
    return () => timers.forEach(clearTimeout)
  }, [autoPlay, reduceMotion, hash])

  return (
    <div className="rounded-xl overflow-hidden" style={{ background: 'rgba(4,8,15,0.9)', border: '1px solid rgba(0,255,180,0.1)' }}>
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3" style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
        <span className="font-mono-cus text-[10px] tracking-[2.5px]" style={{ color: 'rgba(0,255,180,0.69)' }}>
          LEDGER SEALING STEPS
        </span>
        <AnimatePresence>
          {done && (
            <motion.span
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              className="flex items-center gap-1.5 px-2 py-1 rounded font-mono-cus text-[10px] tracking-widest"
              style={{ background: 'rgba(0,255,180,0.1)', color: '#00ffb4', border: '1px solid rgba(0,255,180,0.2)' }}
            >
              <Check size={9} aria-hidden="true" /> {rowHash ? 'SEALED' : 'STEPS'}
            </motion.span>
          )}
        </AnimatePresence>
      </div>

      {/* Steps — horizontal scroll on mobile, full row on desktop */}
      <div className="p-5">
        <ol className="flex items-center gap-0 overflow-x-auto pb-2" tabIndex={0} aria-label="Evidence sealing steps">
          {steps.map((step, i) => {
            const isActive  = activeStep >= i
            const isCurrent = activeStep === i && !done
            const isLast    = i === steps.length - 1

            return (
              <li key={step.id} className="flex items-center shrink-0">
                <motion.div
                  animate={{ scale: isCurrent ? [1, 1.08, 1] : 1 }}
                  transition={{ duration: 0.4, ease: 'easeOut' }}
                  className="flex flex-col items-center gap-2"
                  style={{ minWidth: 92 }}
                >
                  <div
                    className="relative w-10 h-10 rounded-xl flex items-center justify-center"
                    style={{
                      background: isActive ? 'rgba(0,255,180,0.1)' : 'rgba(255,255,255,0.03)',
                      border: `1px solid ${isActive ? 'rgba(0,255,180,0.35)' : 'rgba(255,255,255,0.08)'}`,
                      boxShadow: isCurrent ? '0 0 20px rgba(0,255,180,0.2)' : 'none',
                      transition: 'all 0.35s',
                    }}
                  >
                    <step.Icon size={15} aria-hidden="true" strokeWidth={1.5}
                      style={{ color: isActive ? '#00ffb4' : 'rgba(255,255,255,0.2)', transition: 'color 0.35s' }} />

                    {isCurrent && (
                      <motion.div
                        className="absolute inset-0 rounded-xl"
                        animate={{ opacity: [0.5, 0], scale: [1, 1.5] }}
                        transition={{ duration: 0.8, repeat: Infinity }}
                        style={{ border: '1px solid rgba(0,255,180,0.5)' }}
                      />
                    )}
                    {isActive && !isCurrent && (
                      <motion.div
                        initial={{ scale: 0 }} animate={{ scale: 1 }}
                        className="absolute -top-1 -right-1 w-4 h-4 rounded-full flex items-center justify-center"
                        style={{ background: '#00ffb4' }}
                      >
                        <Check size={8} aria-hidden="true" style={{ color: '#04080f' }} strokeWidth={3} />
                      </motion.div>
                    )}
                  </div>

                  <div className="text-center">
                    <p className="font-display font-semibold text-[10px] leading-tight mb-0.5"
                      style={{ color: isActive ? 'rgba(255,255,255,0.85)' : 'rgba(255,255,255,0.6)', transition: 'color 0.35s' }}>
                      {step.label}
                    </p>
                    <p className="font-mono-cus text-[10px] tracking-wide leading-tight max-w-[92px] mx-auto"
                      title={step.sub}
                      style={{ color: isActive ? 'rgba(0,255,180,0.7)' : 'rgba(255,255,255,0.58)', transition: 'color 0.35s' }}>
                      {step.sub}
                    </p>
                  </div>
                </motion.div>

                {!isLast && (
                  <div className="flex-1 mx-1 mb-8" style={{ minWidth: 20 }} aria-hidden="true">
                    <div className="h-px rounded-full relative overflow-hidden" style={{ background: 'rgba(255,255,255,0.06)', minWidth: 20 }}>
                      <motion.div
                        className="absolute inset-y-0 left-0"
                        animate={{ width: activeStep > i ? '100%' : '0%' }}
                        transition={{ duration: 0.5, ease: 'easeInOut' }}
                        style={{ background: 'linear-gradient(90deg, #00ffb4, rgba(0,255,180,0.3))' }}
                      />
                    </div>
                  </div>
                )}
              </li>
            )
          })}
        </ol>

        {/* Real values, once known */}
        {(hash || rowHash) && activeStep >= 1 && (
          <motion.dl
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            className="mt-4 p-3 rounded-lg font-mono-cus text-[10px] break-all leading-relaxed flex flex-col gap-1"
            style={{ background: 'rgba(0,255,180,0.03)', border: '1px solid rgba(0,255,180,0.08)', color: 'rgba(0,255,180,0.68)' }}
          >
            {hash && (
              <div><dt className="inline" style={{ color: 'rgba(0,255,180,0.65)' }}>FILE SHA-256 · </dt><dd className="inline">{hash}</dd></div>
            )}
            {rowHash && done && (
              <div><dt className="inline" style={{ color: 'rgba(0,255,180,0.65)' }}>RECORD SEAL · </dt><dd className="inline">{rowHash}</dd></div>
            )}
          </motion.dl>
        )}
      </div>
    </div>
  )
}
