import { Navigate, useSearchParams } from 'react-router-dom'

/**
 * Legacy route — redirects to the Label Printing center.
 * Keeps old bookmarks `/products/barcode-print?ids=` working.
 */
export function BarcodePrintPage() {
  const [searchParams] = useSearchParams()
  const qs = searchParams.toString()
  return <Navigate to={qs ? `/labels?${qs}` : '/labels'} replace />
}
