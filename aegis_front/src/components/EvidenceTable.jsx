import { useState, useMemo } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Search, ChevronDown, ChevronUp, ExternalLink } from 'lucide-react'
import { STATUS_LABEL } from '../utils/format'

const STATUS_STYLE = {
  verified:    { bg: 'rgba(0,255,180,0.08)',   border: 'rgba(0,255,180,0.25)',  color: '#00ffb4',  dot: '#00ffb4' },
  compromised: { bg: 'rgba(255,77,77,0.08)',   border: 'rgba(255,77,77,0.3)',   color: '#ff6b6b',  dot: '#ff4d4d' },
  pending:     { bg: 'rgba(168,85,247,0.08)',  border: 'rgba(168,85,247,0.3)',  color: '#c084fc',  dot: '#a855f7' },
}

const FILTERS = [
  { label: 'ALL',         value: null },
  { label: 'VERIFIED',    value: 'verified' },
  { label: 'COMPROMISED', value: 'compromised' },
  { label: 'UNCHECKED',   value: 'pending' },
]

const COLUMNS = [
  { label: 'RECORD',    key: 'id'      },
  { label: 'OFFICER',   key: 'officer' },
  { label: 'TIMESTAMP', key: 'time'    },
  { label: 'MODULE',    key: 'module'  },
  { label: 'STATUS',    key: 'status'  },
  { label: 'RESULT',    key: null      },
]
const GRID = '96px 1.1fr 1fr 100px 118px 1.2fr'

const short = (h, n = 12) => (h ? `${h.slice(0, n)}…` : '—')

export default function EvidenceTable({ data, onSelect }) {
  const [filter,   setFilter]   = useState(null)
  const [query,    setQuery]    = useState('')
  const [sortKey,  setSortKey]  = useState('time')
  const [sortDir,  setSortDir]  = useState('desc')
  const [expanded, setExpanded] = useState(null)

  const filtered = useMemo(() => {
    let rows = [...data]
    if (filter) rows = rows.filter(r => r.status === filter)

    if (query) {
      const q = query.toLowerCase()
      rows = rows.filter(r =>
        [r.id, r.officer, r.hash, r.case_num, r.module, r.prediction, r.gps?.label]
          .some(v => String(v || '').toLowerCase().includes(q))
      )
    }

    rows.sort((a, b) => {
      let av = a[sortKey], bv = b[sortKey]
      if (sortKey === 'time') { av = new Date(av); bv = new Date(bv) }
      return sortDir === 'asc' ? (av > bv ? 1 : -1) : (av < bv ? 1 : -1)
    })
    return rows
  }, [data, filter, query, sortKey, sortDir])

  const toggleSort = (key) => {
    if (sortKey === key) setSortDir(d => d === 'asc' ? 'desc' : 'asc')
    else { setSortKey(key); setSortDir('desc') }
  }

  const toggleRow = id => setExpanded(e => (e === id ? null : id))

  return (
    <div className="flex flex-col gap-4">
      {/* Toolbar */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex gap-1 flex-wrap" role="group" aria-label="Filter by status">
          {FILTERS.map(f => {
            const active = filter === f.value
            return (
              <button
                key={f.label}
                onClick={() => setFilter(f.value)}
                aria-pressed={active}
                className="px-3 py-2 rounded-lg font-mono-cus text-[10px] tracking-[1.5px] transition-all"
                style={{
                  background: active ? 'rgba(0,255,180,0.08)' : 'rgba(255,255,255,0.03)',
                  border:     active ? '1px solid rgba(0,255,180,0.3)' : '1px solid rgba(255,255,255,0.08)',
                  color:      active ? '#00ffb4' : 'rgba(255,255,255,0.65)',
                }}
              >
                {f.label}
              </button>
            )
          })}
        </div>

        <label
          className="flex items-center gap-2 flex-1 min-w-[12rem] rounded-lg px-3 py-2"
          style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)' }}
        >
          <Search size={12} style={{ color: 'rgba(255,255,255,0.66)', flexShrink: 0 }} aria-hidden="true" />
          <span className="sr-only">Search evidence records</span>
          <input
            type="search"
            placeholder="Search ID, officer, case, hash…"
            value={query}
            onChange={e => setQuery(e.target.value)}
            className="bg-transparent outline-none flex-1 min-w-0 font-mono-cus text-[12px] placeholder:text-white/55"
            style={{ color: 'rgba(255,255,255,0.85)' }}
          />
        </label>

        <span className="font-mono-cus text-[10px] tracking-widest ml-auto" style={{ color: 'rgba(255,255,255,0.66)' }} aria-live="polite">
          {filtered.length} RECORD{filtered.length === 1 ? '' : 'S'}
        </span>
      </div>

      {/* Table — scrolls sideways inside its card on narrow screens */}
      <div className="rounded-xl overflow-x-auto" style={{ border: '1px solid rgba(255,255,255,0.06)' }}>
        <div role="table" aria-label="Evidence ledger" aria-rowcount={filtered.length + 1} className="min-w-[720px]">
          {/* Head */}
          <div role="row"
            className="grid font-mono-cus text-[10px] tracking-[2px] px-4 py-3"
            style={{ gridTemplateColumns: GRID, color: 'rgba(255,255,255,0.67)', background: 'rgba(8,13,24,0.8)', borderBottom: '1px solid rgba(255,255,255,0.05)' }}
          >
            {COLUMNS.map(col => (
              <div role="columnheader" key={col.label}
                aria-sort={col.key && sortKey === col.key ? (sortDir === 'asc' ? 'ascending' : 'descending') : undefined}>
                {col.key ? (
                  <button onClick={() => toggleSort(col.key)} className="flex items-center gap-1 text-left hover:text-white transition-colors">
                    {col.label}
                    {sortKey === col.key
                      ? (sortDir === 'asc' ? <ChevronUp size={11} aria-hidden="true" /> : <ChevronDown size={11} aria-hidden="true" />)
                      : <ChevronDown size={11} style={{ opacity: 0.3 }} aria-hidden="true" />}
                  </button>
                ) : col.label}
              </div>
            ))}
          </div>

          {/* Rows */}
          <div role="rowgroup">
            {filtered.length === 0 && (
              <div role="row" className="py-12 text-center font-mono-cus text-[11px]" style={{ color: 'rgba(255,255,255,0.66)' }}>
                <span role="cell">NO RECORDS MATCH FILTER</span>
              </div>
            )}

            <AnimatePresence initial={false}>
              {filtered.map((row, i) => {
                const st    = STATUS_STYLE[row.status] || STATUS_STYLE.pending
                const isExp = expanded === row.id
                const detailId = `evidence-detail-${row.rawId ?? i}`

                return (
                  <motion.div key={row.id} role="presentation" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                    transition={{ delay: Math.min(i, 10) * 0.03 }}>
                    {/* Main row. The expand control is a real button in the first cell (keyboard / screen
                        readers); clicking anywhere else on the row does the same for mouse users. */}
                    <div
                      role="row"
                      onClick={e => { if (!e.target.closest('button')) toggleRow(row.id) }}
                      className="grid items-center px-4 py-3 cursor-pointer transition-colors hover:bg-white/[0.02]"
                      style={{ gridTemplateColumns: GRID, borderBottom: '1px solid rgba(255,255,255,0.04)', background: isExp ? 'rgba(0,255,180,0.03)' : undefined }}
                    >
                      <span role="cell">
                        <button
                          type="button"
                          onClick={() => toggleRow(row.id)}
                          aria-expanded={isExp}
                          aria-controls={detailId}
                          aria-label={`${row.id}, show details`}
                          className="flex items-center gap-1 font-mono-cus text-[11px] rounded"
                          style={{ color: '#00ffb4' }}
                        >
                          {row.id || '—'}
                          <ChevronDown size={11} aria-hidden="true" style={{ transform: isExp ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s' }} />
                        </button>
                      </span>
                      <span role="cell" className="font-display text-xs truncate pr-2" style={{ color: 'rgba(255,255,255,0.8)' }}>{row.officer || '—'}</span>
                      <span role="cell" className="font-mono-cus text-[10px]" style={{ color: 'rgba(255,255,255,0.67)' }}>
                        {row.time ? new Date(row.time).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' }) : '—'}
                      </span>
                      <span role="cell" className="font-mono-cus text-[10px] truncate pr-2" style={{ color: 'rgba(255,255,255,0.68)' }}>{row.module || '—'}</span>
                      <span role="cell">
                        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded font-mono-cus text-[10px] tracking-widest"
                          style={{ background: st.bg, border: `1px solid ${st.border}`, color: st.color }}>
                          <span className="w-1.5 h-1.5 rounded-full" style={{ background: st.dot }} aria-hidden="true" />
                          {STATUS_LABEL[row.status] || 'UNCHECKED'}
                        </span>
                      </span>
                      <span role="cell" className="font-mono-cus text-[10px] truncate" style={{ color: 'rgba(255,255,255,0.68)' }}>
                        {row.prediction || '—'}{row.confidence ? ` · ${row.confidence}%` : ''}
                      </span>
                    </div>

                    {/* Expanded detail */}
                    <AnimatePresence>
                      {isExp && (
                        <motion.div
                          id={detailId}
                          role="row"
                          initial={{ height: 0, opacity: 0 }}
                          animate={{ height: 'auto', opacity: 1 }}
                          exit={{ height: 0, opacity: 0 }}
                          transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
                          style={{ overflow: 'hidden', borderBottom: '1px solid rgba(0,255,180,0.08)', background: 'rgba(0,255,180,0.02)' }}
                        >
                          <div role="cell" aria-colspan={COLUMNS.length}>
                          <dl className="px-4 sm:px-6 py-4 grid gap-3 grid-cols-2 md:grid-cols-4">
                            {[
                              ['CASE',        row.case_num || '—'],
                              ['BADGE',       row.badge    || '—'],
                              ['GPS',         row.gps?.label || 'N/A'],
                              ['FILE',        row.filename || '—'],
                              ['SHA-256',     short(row.hash, 20)],
                              ['LEDGER SEAL', short(row.rowHash, 20)],
                              ['INTEGRITY',   (row.integrity || 'unverified').toUpperCase()],
                              ['CONFIDENCE',  row.confidence ? `${row.confidence}%` : '—'],
                            ].map(([k, v]) => (
                              <div key={k} className="min-w-0">
                                <dt className="font-mono-cus text-[10px] tracking-[2px] mb-0.5" style={{ color: 'rgba(0,255,180,0.74)' }}>{k}</dt>
                                <dd className="font-mono-cus text-[11px] break-all" style={{ color: 'rgba(255,255,255,0.75)' }}>{v}</dd>
                              </div>
                            ))}
                          </dl>

                          <div className="px-4 sm:px-6 pb-4 flex gap-2">
                            <button
                              onClick={() => onSelect?.(row)}
                              className="flex items-center gap-1.5 px-3 py-2 rounded-lg font-mono-cus text-[10px] tracking-widest transition-all"
                              style={{ background: 'rgba(0,255,180,0.08)', border: '1px solid rgba(0,255,180,0.3)', color: '#00ffb4' }}
                            >
                              <ExternalLink size={11} aria-hidden="true" /> FULL ANALYSIS
                            </button>
                          </div>
                          </div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </motion.div>
                )
              })}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </div>
  )
}
