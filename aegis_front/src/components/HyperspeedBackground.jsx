import { useEffect, useRef } from 'react'

// Animated cyber grid background with particle streaks.
// - The static grid is drawn once per resize onto its own canvas, not every frame.
// - Animation pauses while the tab is hidden.
// - With the OS "reduce motion" setting on, only the static grid is drawn.
export default function HyperspeedBackground() {
  const gridRef  = useRef(null)
  const fxRef    = useRef(null)

  useEffect(() => {
    const gridCanvas = gridRef.current
    const canvas     = fxRef.current
    if (!gridCanvas || !canvas) return
    const gctx = gridCanvas.getContext('2d')
    const ctx  = canvas.getContext('2d')
    const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    let raf = null
    let frame = 0

    const drawGrid = () => {
      gctx.clearRect(0, 0, gridCanvas.width, gridCanvas.height)
      gctx.strokeStyle = 'rgba(0,255,180,0.025)'
      gctx.lineWidth = 0.5
      const gs = 36
      gctx.beginPath()
      for (let x = 0; x < gridCanvas.width + gs; x += gs) { gctx.moveTo(x, 0); gctx.lineTo(x, gridCanvas.height) }
      for (let y = 0; y < gridCanvas.height + gs; y += gs) { gctx.moveTo(0, y); gctx.lineTo(gridCanvas.width, y) }
      gctx.stroke()
    }

    const resize = () => {
      for (const c of [gridCanvas, canvas]) { c.width = window.innerWidth; c.height = window.innerHeight }
      drawGrid()
    }
    resize()
    window.addEventListener('resize', resize)

    // Particles — vertical streaks simulating motion
    const particles = Array.from({ length: window.innerWidth < 640 ? 30 : 60 }, () => ({
      x:     Math.random() * window.innerWidth,
      y:     Math.random() * window.innerHeight,
      speed: 0.3 + Math.random() * 1.2,
      len:   20 + Math.random() * 80,
      alpha: 0.05 + Math.random() * 0.15,
      width: 0.5 + Math.random() * 1,
    }))

    const draw = () => {
      frame++
      ctx.clearRect(0, 0, canvas.width, canvas.height)

      // Horizontal glow lines (rare, slow)
      if (frame % 80 === 0) {
        const y = Math.random() * canvas.height
        const grad = ctx.createLinearGradient(0, y, canvas.width, y)
        grad.addColorStop(0,   'transparent')
        grad.addColorStop(0.4, 'rgba(0,255,180,0.04)')
        grad.addColorStop(0.5, 'rgba(0,255,180,0.09)')
        grad.addColorStop(0.6, 'rgba(0,255,180,0.04)')
        grad.addColorStop(1,   'transparent')
        ctx.fillStyle = grad
        ctx.fillRect(0, y - 1, canvas.width, 2)
      }

      // Vertical streaks
      particles.forEach(p => {
        p.y += p.speed
        if (p.y > canvas.height + p.len) {
          p.y = -p.len
          p.x = Math.random() * canvas.width
        }
        const grad = ctx.createLinearGradient(p.x, p.y - p.len, p.x, p.y)
        grad.addColorStop(0, 'transparent')
        grad.addColorStop(1, `rgba(0,255,180,${p.alpha})`)
        ctx.strokeStyle = grad
        ctx.lineWidth   = p.width
        ctx.beginPath()
        ctx.moveTo(p.x, p.y - p.len)
        ctx.lineTo(p.x, p.y)
        ctx.stroke()
      })

      raf = requestAnimationFrame(draw)
    }

    const start = () => { if (raf == null && !motionQuery.matches && !document.hidden) raf = requestAnimationFrame(draw) }
    const stop  = () => { if (raf != null) { cancelAnimationFrame(raf); raf = null } }
    const sync  = () => {
      if (motionQuery.matches || document.hidden) { stop(); if (motionQuery.matches) ctx.clearRect(0, 0, canvas.width, canvas.height) }
      else start()
    }

    sync()
    document.addEventListener('visibilitychange', sync)
    motionQuery.addEventListener?.('change', sync)
    return () => {
      stop()
      window.removeEventListener('resize', resize)
      document.removeEventListener('visibilitychange', sync)
      motionQuery.removeEventListener?.('change', sync)
    }
  }, [])

  return (
    <div aria-hidden="true" className="fixed inset-0 pointer-events-none" style={{ zIndex: 0 }}>
      <canvas ref={gridRef} className="absolute inset-0 w-full h-full" />
      <canvas ref={fxRef}   className="absolute inset-0 w-full h-full" />
    </div>
  )
}
