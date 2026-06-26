import { useState, useEffect } from 'react'
import { api } from '../services/api'
import { useAuth } from '../contexts/AuthContext'

export function DashboardPage() {
  const { user } = useAuth()
  const [projects, setProjects] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    try {
      setLoading(true)
      const data = await api.getDashboard()
      setProjects(data.projects || [])
    } catch (err: any) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function handleAction(projectKey: string, action: 'start' | 'stop' | 'restart') {
    try {
      await api.projectAction(projectKey, action)
      load()
    } catch (err: any) {
      alert(err.message)
    }
  }

  if (loading) return <div className="flex justify-center py-20"><div className="animate-spin h-8 w-8 border-4 border-blue-600 border-t-transparent rounded-full" /></div>

  return (
    <div>
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <div className="text-sm text-slate-500">
          {user?.name} ({user?.email})
        </div>
      </div>

      {error && <div className="bg-red-50 text-red-600 p-3 rounded-lg mb-4">{error}</div>}

      <div className="grid gap-4">
        {projects.map((project) => (
          <div key={project.key} className="bg-white dark:bg-slate-800 rounded-lg shadow p-4">
            <div className="flex justify-between items-center mb-3">
              <div>
                <h2 className="font-semibold text-lg">{project.name}</h2>
                <p className="text-xs text-slate-500">{project.key} · {project.type}</p>
              </div>
              <span className={`px-2 py-1 text-xs rounded-full font-medium ${
                project.status === 'running' ? 'bg-green-100 text-green-700' :
                project.status === 'stopped' ? 'bg-red-100 text-red-700' :
                'bg-yellow-100 text-yellow-700'
              }`}>
                {project.status}
              </span>
            </div>

            {project.containers?.map((c: any) => (
              <div key={c.id} className="flex items-center justify-between bg-slate-50 dark:bg-slate-700/50 rounded p-2 mb-1 text-sm">
                <div className="flex-1">
                  <span className="font-medium">{c.name}</span>
                  <span className="text-slate-400 ml-2 text-xs">{c.image}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`w-2 h-2 rounded-full ${
                    c.status === 'running' ? 'bg-green-500' : 'bg-red-500'
                  }`} />
                  <span className="text-xs text-slate-500 mr-3">{c.ports}</span>
                  <div className="flex gap-1">
                    <button onClick={() => handleAction(project.key, 'start')}
                      className="px-2 py-1 text-xs bg-green-600 text-white rounded hover:bg-green-700">▶</button>
                    <button onClick={() => handleAction(project.key, 'stop')}
                      className="px-2 py-1 text-xs bg-red-600 text-white rounded hover:bg-red-700">⏹</button>
                    <button onClick={() => handleAction(project.key, 'restart')}
                      className="px-2 py-1 text-xs bg-yellow-600 text-white rounded hover:bg-yellow-700">↻</button>
                  </div>
                </div>
              </div>
            ))}

            {project.url && (
              <a href={project.url} target="_blank" rel="noopener noreferrer"
                className="text-xs text-blue-500 hover:underline mt-2 inline-block">
                🔗 {project.url}
              </a>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
