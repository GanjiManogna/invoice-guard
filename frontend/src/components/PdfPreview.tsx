import { useEffect, useRef, useState } from 'react'

// Native PDF viewers can ignore fit-width URL hints for blob URLs. Give the
// viewer a page-sized viewport and scale it to the available panel width.
const viewerWidth = 900

export function PdfPreview({ url }: { url: string }) {
  const container = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(viewerWidth)

  useEffect(() => {
    const element = container.current
    if (!element) return
    const measure = () => setWidth(element.clientWidth)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  const scale = Math.min(1, Math.max(width, 1) / viewerWidth)
  return <div className="pdf-container" ref={container}>
    <iframe title="Original invoice PDF" src={url + '#view=FitH'} className="pdf-preview"
      style={{ width: Math.max(width, viewerWidth), height: `${100 / scale}%`, transform: `scale(${scale})` }} />
  </div>
}
