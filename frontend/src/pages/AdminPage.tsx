import { useState, useEffect } from 'react'
import { api } from '../services/api'

export function AdminPage() {
  const [users, setUsers] = useState<any[]>([])
  const [projects, setProjects] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  async function load() {
    try {
      const data = await api.getAdminData()
      setUsers(data.users || [])
      setProjects(data.projects || [])
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function toggleAdmin(userId: number) {
    await api.toggleAdmin(userId)
    load()
  }

  if (loading) return <div className="animate-spin h-8 w-8 border-4 border-blue-600 border-t-transparent rounded-full mx-auto mt-20" />

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">Panel de Administración</h1>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-800 rounded-lg shadow p-4">
          <h2 className="font-semibold mb-3">Usuarios ({users.length})</h2>
          <div className="space-y-2">
            {users.map((u) => (
              <div key={u.id} className="flex items-center justify-between bg-slate-50 dark:bg-slate-700/50 rounded p-3 text-sm">
                <div>
                  <p className="font-medium">{u.name} {u.is_admin && <span className="text-xs bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded">admin</span>}</p>
                  <p className="text-xs text-slate-500">{u.email}</p>
                </div>
                <button onClick={() => toggleAdmin(u.id)}
                  className={`px-3 py-1 text-xs rounded ${
                    u.is_admin ? 'bg-red-100 text-red-700 hover:bg-red-200' : 'bg-blue-100 text-blue-700 hover:bg-blue-200'
                  }`}>
                  {u.is_admin ? 'Quitar admin' : 'Hacer admin'}
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-800 rounded-lg shadow p-4">
          <h2 className="font-semibold mb-3">Proyectos ({projects.length})</h2>
          <div className="space-y-2">
            {projects.map((p) => (
              <div key={p.key} className="bg-slate-50 dark:bg-slate-700/50 rounded p-3 text-sm">
                <p className="font-medium">{p.name}</p>
                <p className="text-xs text-slate-500">{p.key} · {p.status}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
