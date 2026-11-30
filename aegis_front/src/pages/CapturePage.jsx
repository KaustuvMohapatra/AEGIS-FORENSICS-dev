import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { useNavigate, useLocation } from 'react-router-dom'
import AnimatedUploadZone   from '../components/AnimatedUploadZone'
import LedgerSealVisualizer from '../components/LedgerSealVisualizer'
import LetterGlitchHash     from '../components/LetterGlitchHash'
import TiltedEvidenceCard   from '../components/TiltedEvidenceCard'
import { useEvidenceStore } from '../hooks/useEvidenceStore'
import { CheckCircle2, MapPin, User, FileDigit } from 'lucide-react'
import { analyzeEvidenceAtBackend } from '../utils/api'
import { useToast } from '../components/Toast'
import { formatCoords } from '../utils/format'

// ── Small metadata field display ──────────────────────────
function Field({ label, value, mono = false, dim = false }) {
  return (
    <div>
      <p className="font-mono-cus text-[10px] tracking-[2px] mb-1" style={{ color: 'rgba(0,255,180,0.67)' }}>{label}</p>
      <p className={`text-sm ${mono ? 'font-mono-cus' : 'font-display font-semibold'}`}
        style={{ color: dim ? 'rgba(255,255,255,0.61)' : 'rgba(255,255,255,0.75)' }}>
        {value}
      </p>
    </div>
  )
}


// ── Grab GPS + timestamp + device from browser ────────────
const captureBrowserMetadata = () => {
  return new Promise((resolve) => {
    const metadata = {
      timestamp: new Date().toISOString().replace('T', ' ').slice(0, 19) + ' UTC',
      deviceType: /Mobile|Android|iP(ad|hone)/.test(navigator.userAgent) ? 'Mobile Device' : 'Desktop Workstation',
      location: 'Locating...',
      coords: null,
    }
    if ('geolocation' in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const { latitude: lat, longitude: lng } = pos.coords
          metadata.coords   = { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) }
          metadata.location = formatCoords(lat, lng)
          resolve(metadata)
        },
        () => { metadata.location = 'Location Access Denied'; resolve(metadata) },
        { timeout: 5000 }
      )
    } else {
      metadata.location = 'GPS Unavailable'
      resolve(metadata)
    }
  })
}

export default function CapturePage() {
  const [evidence,     setEvidence]     = useState(null)
  const [officer,      setOfficer]      = useState('')
  const [badge,        setBadge]        = useState('')
  const [caseNum,      setCaseNum]      = useState('')
  const [sealed,       setSealed]       = useState(false)
  const [sealInfo, setSealInfo] = useState(null)   // { ledgerId, rowHash, transitVerified } from the server
  const [isProcessing, setIsProcessing] = useState(false)
  const [showMissing,  setShowMissing]  = useState(false)
  const toast = useToast()


  const location = useLocation()
  useEffect(() => {
    if (location.state?.prefill) {
      setEvidence(location.state.prefill)
    }
  }, [])
  

  // Metadata shown in right panel
  const [metaInfo, setMetaInfo] = useState({
    timestamp:  new Date().toISOString().replace('T', ' ').slice(0, 19) + ' UTC',
    location:   'Awaiting Capture...',
    deviceType: 'Scanning...'
  })

  const { add }  = useEvidenceStore()
  const navigate = useNavigate()

  // ── Step 1: File selected → show preview ──────────────
  const handleFile = async (uploadData) => {
    setEvidence(uploadData)
    setSealed(false)
    const browserMeta = await captureBrowserMetadata()
    setMetaInfo(browserMeta)
  }

  // ── Step 2: Officer clicks SEAL ───────────────────────
  const handleSeal = async () => {
    if (!evidence) return
    const missing = [
      !officer.trim() && 'officer name',
      !badge.trim()   && 'badge number',
      !caseNum.trim() && 'case number',
    ].filter(Boolean)
    if (missing.length) {
      setShowMissing(true)
      const list = missing.length > 1 ? `${missing.slice(0, -1).join(', ')} and ${missing.at(-1)}` : missing[0]
      toast.warning('OFFICER DETAILS REQUIRED', `Fill in the ${list} before sealing evidence.`)
      return
    }

    setIsProcessing(true)
    setSealed(true)
    setSealInfo(null)

    try {
      // Send image to Python backend → CNN inference
      const aiResults = await analyzeEvidenceAtBackend(
        evidence.file,
        evidence.moduleType,
        officer.trim(),
        caseNum.trim(),
        { clientHash: evidence.hash, badge: badge.trim(), gps: metaInfo.coords },
      )
      setSealInfo({ ledgerId: aiResults.ledger_id, rowHash: aiResults.row_hash, transitVerified: aiResults.transit_verified })
      toast.success('EVIDENCE SEALED',
        `Ledger record #${aiResults.ledger_id}` + (aiResults.transit_verified ? ' · device hash matches server hash.' : '.'))

      // Save to local store with ALL fields including CNN results
      add({
        officer:    officer,
        badge:      badge,
        caseNum:    caseNum,
        gps:        { label: metaInfo.location },
        hash:       evidence.hash,
        prediction: aiResults.prediction,   // ← CNN label e.g. "Biological / Bloodstain Confirmed"
        confidence: aiResults.confidence,   // ← CNN score e.g. 94.2
        module:     aiResults.module_used,  // ← which model ran
        filename:   evidence.name,
        file_path:  aiResults.file_path,    // ← URL to saved image on server
      })

      // Build final payload for analysis page
      const finalizedEvidence = {
        ...evidence,
        officer,
        badge,
        caseNum,
        browserMetadata: metaInfo,
        exifMetadata:    aiResults.metadata,
        prediction:      aiResults.prediction,
        confidence:      aiResults.confidence,
        module_used:     aiResults.module_used,
        bounding_box:    aiResults.bounding_box || null,
      }

      // Let the sealing steps finish, then route to analysis
      setTimeout(() => {
        navigate('/analysis', { state: { evidence: finalizedEvidence } })
      }, 3500)

    } catch (error) {
      console.error('Pipeline Error:', error)
      toast.error('SEAL FAILED', error.message)
      setSealed(false)
    } finally {
      setIsProcessing(false)
    }
  }

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex flex-col gap-8">

      {/* ── Header ── */}
      <div>
        <p className="font-mono-cus text-[10px] tracking-[3px] mb-2" style={{ color: 'rgba(0,255,180,0.68)' }}>PHASE 01</p>
        <h1 className="font-display font-extrabold text-3xl" style={{ letterSpacing: '-1px' }}>
          Smart Evidence <span style={{ color: '#00ffb4' }}>Capture</span>
        </h1>
        <p className="font-display text-sm mt-2" style={{ color: 'rgba(255,255,255,0.62)' }}>
          Every photo is fingerprinted with SHA-256 on this device, GPS- and time-stamped, then sealed into the hash-chained evidence ledger.
        </p>
      </div>

      <div className="grid gap-6 grid-cols-1 lg:grid-cols-[1fr_360px]">

        {/* ── Left: upload zone or evidence preview ── */}
        <div className="flex flex-col gap-5">
          {!evidence ? (
            <div className={isProcessing ? 'opacity-50 pointer-events-none' : ''}>
              <AnimatedUploadZone onFile={handleFile} />
            </div>
          ) : (
            <>
              {/* 3D tilt card showing the uploaded image */}
              <TiltedEvidenceCard evidence={evidence} />

              {/* SHA-256 glitch hash reveal */}
              <LetterGlitchHash hash={evidence.hash} />

              {/* Seal button or transmission status */}
              {!sealed ? (
                <motion.button
                  whileHover={{ scale: 1.02 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={handleSeal}
                  className="w-full py-4 rounded-xl font-display font-bold text-sm tracking-widest transition-all"
                  style={{ background: '#00ffb4', color: '#04080f', letterSpacing: '2px' }}
                >
                  ◎  SEAL & TRANSMIT TO AEGIS CORE
                </motion.button>
              ) : (
                <motion.div
                  initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }}
                  className="w-full py-4 rounded-xl flex items-center justify-center gap-3 font-mono-cus text-[11px] tracking-widest"
                  style={{ background: 'rgba(0,255,180,0.08)', border: '1px solid rgba(0,255,180,0.25)', color: '#00ffb4' }}
                >
                  {isProcessing
                    ? <span className="animate-pulse">TRANSMITTING SECURE PAYLOAD...</span>
                    : <><CheckCircle2 size={14} /> EVIDENCE SEALED · ROUTING TO ANALYSIS</>
                  }
                </motion.div>
              )}

              {/* Reset button */}
              {!sealed && (
                <button
                  onClick={() => { setEvidence(null); setSealed(false) }}
                  className="font-mono-cus text-[10px] tracking-widest text-center mt-2"
                  style={{ color: 'rgba(255,255,255,0.6)' }}
                >
                  CAPTURE NEW EVIDENCE →
                </button>
              )}
            </>
          )}
        </div>

        {/* ── Right: officer fields + auto metadata (shown first on small screens) ── */}
        <div className="flex flex-col gap-4 order-first lg:order-none">

          {/* Officer details form */}
          <div className="rounded-xl p-5" style={{ background: 'rgba(8,13,24,0.8)', border: '1px solid rgba(255,255,255,0.06)' }}>
            <div className="flex items-center gap-2 mb-4">
              <User size={12} style={{ color: 'rgba(0,255,180,0.7)' }} />
              <p className="font-mono-cus text-[10px] tracking-[2px]" style={{ color: 'rgba(0,255,180,0.69)' }}>OFFICER DETAILS</p>
            </div>
            <div className="flex flex-col gap-3">
              {[
                { label: 'OFFICER NAME', val: officer,  set: setOfficer,  ph: 'Off. R. Sharma'   },
                { label: 'BADGE NUMBER', val: badge,    set: setBadge,    ph: 'OD-4471'          },
                { label: 'CASE NUMBER',  val: caseNum,  set: setCaseNum,  ph: 'CAS-2024-0042'    },
              ].map(f => {
                const invalid = showMissing && !f.val.trim()
                const idleBorder = invalid ? 'rgba(255,77,77,0.6)' : 'rgba(255,255,255,0.07)'
                return (
                <div key={f.label}>
                  <label htmlFor={`officer-${f.label}`} className="block font-mono-cus text-[10px] tracking-[2px] mb-1" style={{ color: invalid ? '#ff4d4d' : 'rgba(0,255,180,0.66)' }}>
                    {f.label} <span aria-hidden="true">*</span>
                  </label>
                  <input
                    id={`officer-${f.label}`}
                    value={f.val}
                    onChange={e => f.set(e.target.value)}
                    placeholder={f.ph}
                    disabled={sealed}
                    required
                    aria-invalid={invalid}
                    className="w-full rounded-lg px-3 py-2 font-mono-cus text-xs outline-none transition-all disabled:opacity-50"
                    style={{ background: 'rgba(255,255,255,0.03)', border: `1px solid ${idleBorder}`, color: 'rgba(255,255,255,0.7)' }}
                    onFocus={e => e.target.style.borderColor = 'rgba(0,255,180,0.3)'}
                    onBlur={e  => e.target.style.borderColor = idleBorder}
                  />
                </div>
                )
              })}
            </div>
          </div>

          {/* Auto-captured metadata (GPS, time, device) */}
          <div className="rounded-xl p-5" style={{ background: 'rgba(8,13,24,0.8)', border: '1px solid rgba(255,255,255,0.06)' }}>
            <div className="flex items-center gap-2 mb-4">
              <MapPin size={12} style={{ color: 'rgba(0,255,180,0.7)' }} />
              <p className="font-mono-cus text-[10px] tracking-[2px]" style={{ color: 'rgba(0,255,180,0.69)' }}>AUTO-CAPTURED METADATA</p>
            </div>
            <div className="flex flex-col gap-3">
              <Field label="GPS COORDINATES" value={metaInfo.location}                         mono />
              <Field label="TIMESTAMP (UTC)"  value={metaInfo.timestamp}                        mono />
              <Field label="DEVICE"           value={metaInfo.deviceType}         />
            </div>
          </div>

          {/* What sealing does */}
          <div className="rounded-xl p-4" style={{ background: 'rgba(0,255,180,0.03)', border: '1px solid rgba(0,255,180,0.1)' }}>
            <div className="flex items-center gap-2 mb-2">
              <FileDigit size={12} style={{ color: '#00ffb4' }} aria-hidden="true" />
              <p className="font-mono-cus text-[10px] tracking-[2px]" style={{ color: 'rgba(0,255,180,0.7)' }}>WHAT SEALING DOES</p>
            </div>
            <p className="font-display text-xs leading-relaxed" style={{ color: 'rgba(255,255,255,0.63)' }}>
              The server re-hashes the upload and rejects it if the hash differs from this device's.
              The original file is stored under its hash and never overwritten, and the record is
              chained to the one before it, so later edits to the file or the record are detected.
            </p>
          </div>
        </div>
      </div>

      {/* ── Sealing steps — shown after sealing ── */}
      {sealed && evidence && (
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
          <p className="font-mono-cus text-[10px] tracking-[3px] mb-4" style={{ color: 'rgba(0,255,180,0.66)' }}>
            PHASE 02 · {sealInfo ? 'SEALED INTO LEDGER' : 'SEALING INTO LEDGER…'}
          </p>
          <LedgerSealVisualizer hash={evidence.hash} autoPlay
            ledgerId={sealInfo?.ledgerId} rowHash={sealInfo?.rowHash} transitVerified={sealInfo?.transitVerified} />
        </motion.div>
      )}

    </motion.div>
  )
}