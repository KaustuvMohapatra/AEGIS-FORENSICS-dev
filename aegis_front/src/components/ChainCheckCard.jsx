import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Link2, Link2Off, RefreshCw, ShieldCheck, Copy, Check } from 'lucide-react'
import { verifyLedgerChain } from '../utils/api'
import { useToast } from './Toast'

const PROBLEM_LABEL = {
  BROKEN_LINK:    'CHAIN BROKEN',
  ALTERED_RECORD: 'RECORD ALTERED',
}

// Walks the whole hash-chained ledger on the backend (GET /verify-chain) and shows
// whether every row still links to the one before it and matches its own seal.
export default function ChainCheckCard() {
  const [running, setRunning] = useState(false)
  const [report,  setReport]  = useState(null)
  const [copied,  setCopied]  = useState(false)
  const toast = useToast()

  const run = async () => {
    setRunning(true)
    try {
      const r = await verifyLedgerChain()
      setReport(r)
      if (!r.valid) toast.error('LEDGER CHAIN BROKEN', `First problem at evidence #${r.first_broken_id}.`)
    } catch (e) {
      toast.error('CHAIN CHECK FAILED', e.message)
    } finally {
      setRunning(false)
    }
  }

  const copyHead = async () => {
    try {
      await navigator.clipboard.writeText(report.head_hash)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      toast.warning('COPY FAILED', 'Select the hash and copy it manually.')
    }
  }

  const ok    = report?.valid
  const color = !report ? '#00ffb4' : ok ? '#00ffb4' : '#ff4d4d'
  const Icon  = !report ? Link2 : ok ? ShieldCheck : Link2Off

  return (
    <div className="rounded-xl p-5" style={{ background: 'rgba(8,13,24,0.8)', border: `1px solid ${report ? `${color}40` : 'rgba(255,255,255,0.06)'}` }}>
      <div className="flex flex-wrap items-start gap-4 justify-between">
        <div className="flex items-start gap-3 min-w-0" style={{ flex: '1 1 280px' }}>
          <div className="rounded-lg p-2 shrink-0" style={{ background: `${color}12`, border: `1px solid ${color}30` }}>
            <Icon size={16} style={{ color }} aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="font-mono-cus text-[10px] tracking-[2px] mb-1" style={{ color: 'rgba(0,255,180,0.7)' }}>LEDGER HASH CHAIN</p>
            <p className="font-display text-xs" style={{ color: 'rgba(255,255,255,0.64)' }}>
              Every record is sealed with SHA-256 over its contents and the previous record's seal.
              Editing, deleting or reordering any record breaks the chain from that point on.
            </p>
          </div>
        </div>
        <button
          onClick={run}
          disabled={running}
          className="flex items-center gap-2 px-4 py-2.5 rounded-lg font-mono-cus text-[10px] tracking-[1.5px] transition-all disabled:opacity-60 shrink-0"
          style={{ background: 'rgba(0,255,180,0.08)', border: '1px solid rgba(0,255,180,0.3)', color: '#00ffb4' }}
        >
          {running ? <><RefreshCw size={12} className="animate-spin" /> VERIFYING…</> : <><Link2 size={12} /> VERIFY FULL CHAIN</>}
        </button>
      </div>

      <AnimatePresence>
        {report && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
            <div className="mt-4 pt-4 flex flex-col gap-3" style={{ borderTop: '1px solid rgba(255,255,255,0.05)' }}>
              <p className="font-mono-cus text-[11px] tracking-[2px]" style={{ color }} role="status">
                {ok
                  ? `CHAIN INTACT · ${report.total} RECORD${report.total === 1 ? '' : 'S'} VERIFIED`
                  : `${report.issues.length} PROBLEM${report.issues.length === 1 ? '' : 'S'} FOUND · ${report.total} RECORD${report.total === 1 ? '' : 'S'} CHECKED`}
              </p>

              {!ok && (
                <ul className="flex flex-col gap-2">
                  {report.issues.map((iss, i) => (
                    <li key={`${iss.evidence_id}-${iss.problem}-${i}`} className="rounded-lg px-3 py-2"
                      style={{ background: 'rgba(255,77,77,0.06)', border: '1px solid rgba(255,77,77,0.2)' }}>
                      <p className="font-mono-cus text-[10px] tracking-[1.5px]" style={{ color: '#ff4d4d' }}>
                        EVD-{String(iss.evidence_id).padStart(4, '0')} · {PROBLEM_LABEL[iss.problem] || iss.problem}
                      </p>
                      <p className="font-display text-xs mt-0.5" style={{ color: 'rgba(255,255,255,0.66)' }}>{iss.detail}</p>
                    </li>
                  ))}
                </ul>
              )}

              <div>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <p className="font-mono-cus text-[10px] tracking-[2px]" style={{ color: 'rgba(255,255,255,0.63)' }}>HEAD HASH</p>
                  <button onClick={copyHead} aria-label="Copy head hash"
                    className="flex items-center gap-1 font-mono-cus text-[10px] tracking-[1px] opacity-70 hover:opacity-100"
                    style={{ color: '#00ffb4' }}>
                    {copied ? <><Check size={11} /> COPIED</> : <><Copy size={11} /> COPY</>}
                  </button>
                </div>
                <p className="font-mono-cus text-[10px] break-all" style={{ color: 'rgba(0,255,180,0.74)' }}>{report.head_hash}</p>
                <p className="font-display text-[11px] mt-1.5" style={{ color: 'rgba(255,255,255,0.63)' }}>
                  Record this hash outside the system (case notes, email). Rows removed from the very end of the
                  ledger can only be detected by comparing against a head hash saved earlier.
                </p>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
