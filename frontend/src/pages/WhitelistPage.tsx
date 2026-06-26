import { useState, useEffect, FormEvent } from 'react'
import { api } from '../services/api'
import type { WhitelistIP } from '../types'

export function WhitelistPage() {
  const [ips, setIps] = useState<WhitelistIP[]>([])
  const [loading, setLoading] = useState(true)
  const [newIP, setNewIP] = useState('')
  const [newLabel, setNewLabel] = useState('')

  async function load() {
    try {
      const data = await api.getWhitelist()
      setIps(data.ips || [])
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function handleAdd(e: FormEvent) {
    e.preventDefault()
    if (!newIP) return
    try {
      await api.addWhitelist(newIP, newLabel)
      setNewIP('')
      setNewLabel('')
      load()
    } catch (err: any) {
      alert(err.message)
    }
  }

  async function handleRemove(ip: string) {
    try {
      await api.removeWhitelist(ip)
      load()
    } catch (err: any) {
      alert(err.message)
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Whitelist de IPs</h1>

      <form onSubmit={handleAdd} className="bg-white dark:bg-slate-800 rounded-lg shadow p-4 mb-6 flex gap-3">
        <input type="text" value={newIP} onChange={(e) => setNewIP(e.target.value)}
          placeholder="IP (ej: 181.66.176.7)" className="flex-1 px-3 py-2 border rounded-lg dark:bg-slate-700 text-sm" required />
        <input type="text" value={newLabel} onChange={(e) => setNewLabel(e.target.value)}
          placeholder="Etiqueta (ej: Rony Laptop)" className="flex-1 px-3 py-2 border rounded-lg dark:bg-slate-700 text-sm" />
        <button type="submit" className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 text-sm font-medium">Agregar</button>
      </form>

      {loading ? (
        <div className="animate-spin h-8 w-8 border-4 border-blue-600 border-t-transparent rounded-full mx-auto" />
      ) : (
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow">
          {ips.map((entry) => (
            <div key={entry.ip} className="flex items-center justify-between p-3 border-b last:border-0 dark:border-slate-700">
              <div>
                <code className="bg-slate-100 dark:bg-slate-700 px-2 py-0.5 rounded text-sm font-mono">{entry.ip}</code>
                {entry.label && <span className="ml-2 text-sm text-slate-500">{entry.label}</span>}
              </div>
              <div className="flex items-center gap-3">
                <span className="text-xs text-slate-400">{entry.added_at}</span>
                <button onClick={() => handleRemove(entry.ip)}
                  className="px-2 py-1 text-xs bg-red-100 text-red-700 rounded hover:bg-red-200">Eliminar</button>
              </div>
            </div>
          ))}
          {ips.length === 0 && <p className="p-4 text-sm text-slate-500 text-center">No hay IPs en la whitelist</p>}
        </div>
      )}
    </div>
  )
}
