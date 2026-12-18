import { useEffect, useRef, useState } from 'react'
import { RotateCcw, RotateCw, ZoomIn, ZoomOut, Maximize, RefreshCcw } from 'lucide-react'

export function ImagePreview({ url }: { url: string }) {
  const viewport = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ width: 0, height: 0 })
  const [natural, setNatural] = useState({ width: 0, height: 0 })
  const [rotation, setRotation] = useState(0)
  const [zoom, setZoom] = useState(1)
  useEffect(() => {
    const el = viewport.current
    if (!el) return
    const measure = () => setSize({ width: el.clientWidth, height: el.clientHeight })
    const observer = new ResizeObserver(measure)
    observer.observe(el); measure()
    return () => observer.disconnect()
  }, [])
  const sideways = Math.abs(rotation % 180) === 90
  const w = sideways ? natural.height : natural.width
  const h = sideways ? natural.width : natural.height
  const fit = w && h ? Math.min(size.width / w, size.height / h) : 0
  const scale = fit * zoom
  const resetScroll = () => {
    if (viewport.current) { viewport.current.scrollLeft = 0; viewport.current.scrollTop = 0 }
  }
  function fitView(resetRotation: boolean) {
    setZoom(1)
    if (resetRotation) setRotation(0)
    resetScroll()
  }
  const controls = [
    { label: 'Rotate left', icon: RotateCcw, action: () => { setRotation(r => (r - 90) % 360); resetScroll() } },
    { label: 'Rotate right', icon: RotateCw, action: () => { setRotation(r => (r + 90) % 360); resetScroll() } },
    { label: 'Zoom out', icon: ZoomOut, action: () => setZoom(z => Math.max(0.5, z / 1.25)), disabled: zoom <= 0.5 },
    { label: 'Zoom in', icon: ZoomIn, action: () => setZoom(z => Math.min(4, z * 1.25)), disabled: zoom >= 4 },
    { label: 'Fit to view', icon: Maximize, action: () => fitView(false) },
    { label: 'Reset view', icon: RefreshCcw, action: () => fitView(true) },
  ]
  return <div className="image-viewer">
    <div className="image-tools" aria-label="Image preview controls">{controls.map(({ label, icon: Icon, action, disabled }) =>
      <button key={label} className="mini-button" type="button" title={label} aria-label={label} onClick={action} disabled={disabled}><Icon size={16} /></button>)}</div>
    <div ref={viewport} className="image-viewport" tabIndex={0} aria-label="Scrollable image preview">
      <div className="image-stage" style={{ width: Math.max(size.width, w * scale), height: Math.max(size.height, h * scale) }}>
        <div style={{ position: 'absolute', left: '50%', top: '50%', width: w * scale, height: h * scale, transform: 'translate(-50%, -50%)' }}>
          <img src={url} alt="Original invoice" onLoad={e => setNatural({ width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight })}
            style={{ position: 'absolute', left: '50%', top: '50%', width: natural.width * scale, height: natural.height * scale,
              maxWidth: 'none', transform: `translate(-50%, -50%) rotate(${rotation}deg)` }} />
        </div>
      </div>
    </div>
  </div>
}
