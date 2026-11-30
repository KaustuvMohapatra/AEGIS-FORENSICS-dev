import { motion, useReducedMotion } from 'framer-motion'
import { useEffect, useState } from 'react'

// Derive headline numbers from the live ledger (see useEvidenceStore).
// `integrity` is the raw backend state: unverified | verified | compromised | missing.
function computeStats(log = []) {
  const total    = log.length
  const cases    = new Set(log.map(r => r.case_num).filter(Boolean)).size
  const verified = log.filter(r => r.integrity === 'verified').length
  const alerts   = log.filter(r => r.integrity === 'compromised' || r.integrity === 'missing').length
  return [
    { label: 'ACTIVE CASES',     value: cases,  suffix: '' },
    { label: 'EVIDENCE RECORDS', value: total,  suffix: '' },
    { label: 'HASH VERIFIED',    value: total ? Math.round((verified / total) * 100) : 0, suffix: '%' },
    { label: 'TAMPER ALERTS',    value: alerts, suffix: '', accent: alerts > 0 ? 'red' : undefined },
  ]
}

function useCountUp(target, duration = 1400, delay = 0) {
  const [val, setVal] = useState(0)
  const reduceMotion = useReducedMotion()
  useEffect(() => {
    if (reduceMotion) { setVal(target); return }
    let raf
    const t = setTimeout(() => {
      const start = performance.now()
      const tick = (now) => {
        const p = Math.min((now - start) / duration, 1)
        const ease = 1 - Math.pow(1 - p, 3)
        setVal(Math.floor(ease * target))
        if (p < 1) raf = requestAnimationFrame(tick)
        else setVal(target)
      }
      raf = requestAnimationFrame(tick)
    }, delay)
    // Cancel both the pending start and any in-flight frame so a new
    // target (e.g. once the ledger loads) never races an old animation.
    return () => { clearTimeout(t); cancelAnimationFrame(raf) }
  }, [target, duration, delay, reduceMotion])
  return val
}

function StatCell({ stat, index, count }) {
  const val = useCountUp(stat.value, 1200, 400 + index * 100)
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1,  y:  0 }}
      transition={{ delay: 0.2 + index * 0.07, duration: 0.5, ease: [0.16,1,0.3,1] }}
      className={[
        'flex flex-col justify-center px-4 sm:px-6 py-5',
        index % 2 === 0 ? 'border-r' : '',                      // 2-col: divider between pairs
        index < 2 ? 'border-b md:border-b-0' : '',               // 2-col: divider between rows
        index < count - 1 ? 'md:border-r' : 'md:border-r-0',     // 4-col: dividers between all
      ].join(' ')}
      style={{ borderColor: 'rgba(255,255,255,0.06)' }}
    >
      <p
        className="font-mono-cus text-2xl font-bold leading-none mb-1"
        style={{ color: stat.accent === 'red' ? '#ff4d4d' : '#00ffb4' }}
      >
        {val.toLocaleString()}{stat.suffix}
      </p>
      <p className="font-mono-cus text-[10px] tracking-[2px]" style={{ color: 'rgba(255,255,255,0.61)' }}>
        {stat.label}
      </p>
    </motion.div>
  )
}

export default function StatsBar({ log = [] }) {
  const stats = computeStats(log)
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ delay: 0.15 }}
      className="grid grid-cols-2 md:grid-cols-4 mb-8 rounded-xl overflow-hidden"
      style={{
        background: 'rgba(8,13,24,0.8)',
        border: '1px solid rgba(255,255,255,0.06)',
      }}
    >
      {stats.map((s, i) => <StatCell key={s.label} stat={s} index={i} count={stats.length} />)}
    </motion.div>
  )
}
