import { useState, useEffect } from 'react'
import { api } from '../services/api'
import type { AuditLog } from '../types'

export function AuditPage() {
  const [logs, setLogs] = useState<AuditLog[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getAuditLog()
      .then((data: any) => setLogs(data.logs || []))
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Registro de Auditoría</h1>

      {loading ? (
        <div className="animate-spin h-8 w-8 border-4 border-blue-600 border-t-transparent rounded-full mx-auto" />
      ) : (
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-700">
              <tr>
                <th className="text-left p-3 font-medium">Usuario</th>
                <th className="text-left p-3 font-medium">Acción</th>
                <th className="text-left p-3 font-medium">Detalle</th>
                <th className="text-left p-3 font-medium">IP</th>
                <th className="text-left p-3 font-medium">Fecha</th>
              </tr>
            </thead>
            <tbody className="divide-y dark:divide-slate-700">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-slate-50 dark:hover:bg-slate-700/50">
                  <td className="p-3">{log.user_email}</td>
                  <td className="p-3">
                    <span className="px-2 py-0.5 bg-slate-100 dark:bg-slate-700 rounded text-xs font-mono">{log.action}</span>
                  </td>
                  <td className="p-3 text-slate-500 max-w-xs truncate">{log.detail}</td>
                  <td className="p-3 text-xs font-mono">{log.ip}</td>
                  <td className="p-3 text-xs text-slate-500">{log.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {logs.length === 0 && <p className="p-4 text-sm text-slate-500 text-center">No hay registros</p>}
        </div>
      )}
    </div>
  )
}
