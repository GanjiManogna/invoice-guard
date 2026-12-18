import { createBrowserRouter, RouterProvider, Link } from 'react-router-dom'
import { Shell } from './components/Shell'
import { DashboardPage, InvoiceHistoryPage } from './pages/Overview'
import { UploadPage } from './pages/UploadPage'
import { InvoiceReviewPage } from './pages/InvoiceReviewPage'
import { DocumentProvider } from './context/Documents'
import { DemoAccess } from './components/DemoAccess'

function NotFound() {
  return <div className="page"><div className="eyebrow">INVOICEGUARD</div><h1>Page not found</h1><p>This address does not match a workspace page.</p><Link className="button primary" to="/">Return to overview</Link></div>
}
export const router = createBrowserRouter([{ path: '/', element: <Shell />, children: [
  { index: true, element: <DashboardPage /> }, { path: 'upload', element: <UploadPage /> },
  { path: 'invoices', element: <InvoiceHistoryPage /> }, { path: 'invoices/:id', element: <InvoiceReviewPage /> },
  { path: '*', element: <NotFound /> },
] }])
export function App() { return <DemoAccess><DocumentProvider><RouterProvider router={router} /></DocumentProvider></DemoAccess> }
