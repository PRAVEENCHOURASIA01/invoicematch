import type { ResultDetail } from '../api/types'
import { useLoad } from '../lib/load'
import { Link } from '../lib/location'
import { useSession } from '../lib/session'
import { InvoiceDetail } from '../review/InvoiceDetail'
import { Problem, Waiting } from '../ui/parts'

export function InvoicePage({ id }: { id: string }) {
  const { board } = useSession()
  const result = useLoad<ResultDetail>(`/results/${id}`)
  return (
    <>
      <Link to="/invoices" className="mb-3 inline-block text-accent hover:underline">
        ← Invoices
      </Link>
      {result.error && <Problem message={result.error} retry={result.reload} />}
      {result.busy && <Waiting lines={10} />}
      {result.data && (
        <InvoiceDetail
          result={result.data}
          refresh={result.reload}
          decided={(reviewed) => {
            result.replace(reviewed)
            board.reload()
          }}
        />
      )}
    </>
  )
}
