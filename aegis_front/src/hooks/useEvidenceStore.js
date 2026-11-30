import { useState, useCallback, useEffect } from 'react'
import { getLedger } from '../utils/api'
import { formatCoords, statusFromIntegrity } from '../utils/format'

// Global in-memory store — shared across all components
let _log = []
const _listeners = new Set()
function notify() { _listeners.forEach(fn => fn([..._log])) }

export function useEvidenceStore() {
  const [log, setLog]           = useState([..._log])
  const [isLoading, setIsLoading] = useState(false)

  // Subscribe this component to store updates
  useEffect(() => {
    _listeners.add(setLog)
    return () => _listeners.delete(setLog)
  }, [])

  // Pull real data from the backend ledger
  const fetchLedger = useCallback(async () => {
    setIsLoading(true)
    try {
      const dbData = await getLedger()

      // Map SQLite rows → UI shape
      _log = dbData.map(row => ({
        id:         `EVD-${String(row.id).padStart(4, '0')}`,
        rawId:      row.id,
        caseNum:    row.case_num,
        case_num:   row.case_num,
        officer:    row.officer_name,
        badge:      row.badge       || '—',
        time:       row.timestamp,
        hash:       row.sha256_hash,
        prediction: row.prediction  || '—',        // ← CNN result
        confidence: row.confidence  || 0,           // ← CNN confidence
        module:     row.module_used || '—',         // ← which AI module
        filename:   row.filename,
        file_path:  row.file_path,
        status:     statusFromIntegrity(row.integrity),
        integrity:  row.integrity || 'unverified',  // raw: unverified | verified | compromised | missing
        gps:        row.gps_lat != null && row.gps_lng != null
                      ? { lat: row.gps_lat, lng: row.gps_lng, label: formatCoords(row.gps_lat, row.gps_lng) }
                      : { label: 'N/A' },
        rowHash:    row.row_hash  || null,
        prevHash:   row.prev_hash || null,
      }))
      notify()
    } catch (e) {
      console.error('fetchLedger failed:', e)
    } finally {
      setIsLoading(false)
    }
  }, [])

  // Add a new entry locally after capture — now saves ALL fields
  const add = useCallback((entry) => {
    const newEntry = {
      id:         `EVD-${String(_log.length + 1).padStart(4, '0')}`,
      rawId:      null,
      caseNum:    entry.caseNum    || entry.case || 'CAS-UNKNOWN',
      case_num:   entry.caseNum    || entry.case || 'CAS-UNKNOWN',
      officer:    entry.officer    || 'Unknown',
      badge:      entry.badge      || '—',
      time:       new Date().toISOString(),
      hash:       entry.hash       || '',
      prediction: entry.prediction || '—',          // ← now saved
      confidence: entry.confidence || 0,             // ← now saved
      module:     entry.module     || '—',           // ← now saved
      filename:   entry.filename   || '',
      file_path:  entry.file_path  || '',
      status:     'pending',
      integrity:  'unverified',
      gps:        entry.gps        || { label: 'N/A' },
    }
    _log = [newEntry, ..._log]
    notify()
    return newEntry
  }, [])

  return { log, add, fetchLedger, isLoading }
}