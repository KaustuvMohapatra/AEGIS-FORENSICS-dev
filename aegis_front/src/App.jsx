import { BrowserRouter, Routes, Route, useLocation, Link } from 'react-router-dom'
import { AnimatePresence, MotionConfig } from 'framer-motion'
import HyperspeedBackground from './components/HyperspeedBackground'
import TopNav               from './components/TopNav'
import { ToastProvider }    from './components/Toast'
import Dashboard    from './pages/Dashboard'
import CapturePage  from './pages/CapturePage'
import EvidencePage from './pages/EvidencePage'
import AnalysisPage from './pages/AnalysisPage'
import VerifyPage   from './pages/VerifyPage'

function AnimatedRoutes() {
  const location = useLocation()
  return (
    <AnimatePresence mode="wait">
      <Routes location={location} key={location.pathname}>
        <Route path="/"         element={<Dashboard />}    />
        <Route path="/capture"  element={<CapturePage />}  />
        <Route path="/evidence" element={<EvidencePage />} />
        <Route path="/analysis" element={<AnalysisPage />} />
        <Route path="/verify"   element={<VerifyPage />}   />
        <Route path="*"         element={<NotFound />}     />
      </Routes>
    </AnimatePresence>
  )
}

function NotFound() {
  return (
    <div style={{ display:'flex', flexDirection:'column', alignItems:'center', justifyContent:'center', minHeight:'60vh', textAlign:'center' }}>
      <p style={{ fontFamily:'Space Mono,monospace', fontSize:10, letterSpacing:'3px', color:'rgba(0,255,180,0.74)', marginBottom:16 }}>404 · NOT FOUND</p>
      <h1 style={{ fontFamily:'Syne,sans-serif', fontWeight:800, fontSize:48, color:'rgba(255,255,255,0.75)', letterSpacing:'-2px', marginBottom:20 }}>No record.</h1>
      <Link to="/" style={{ fontFamily:'Space Mono,monospace', fontSize:11, letterSpacing:'2px', color:'#00ffb4', textDecoration:'none' }}>← RETURN TO DASHBOARD</Link>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      {/* Honour the OS "reduce motion" setting for every framer-motion animation */}
      <MotionConfig reducedMotion="user">
      <ToastProvider>
      <a href="#main" className="skip-link">Skip to main content</a>
      <HyperspeedBackground />
      <TopNav />
      <main id="main" tabIndex={-1} className="relative z-[1] mx-auto w-full max-w-[1200px] px-4 sm:px-8 pt-20 pb-16 sm:pb-20 outline-none">
        <AnimatedRoutes />
      </main>
      <footer className="relative z-[1] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-4 sm:px-8 py-5 font-mono-cus text-[10px] tracking-[1.5px]"
        style={{ borderTop:'1px solid rgba(255,255,255,0.05)', color:'rgba(255,255,255,0.66)' }}>
        <span>AEGIS-FORENSICS v7.0 · AUTOMATED EVIDENCE GUARD &amp; IDENTIFICATION SYSTEM</span>
        <span>SHA-256 SEALED · HASH-CHAINED LEDGER</span>
      </footer>
      </ToastProvider>
      </MotionConfig>
    </BrowserRouter>
  )
}