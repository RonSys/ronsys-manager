import { useState, FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../services/api'

export function RegisterPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setSuccess('')
    setLoading(true)
    try {
      await api.register(email, password, name)
      setSuccess('Cuenta creada. Revisa tu correo o contacta al administrador.')
    } catch (err: any) {
      setError(err.message || 'Error al registrarse')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-900 to-slate-800">
      <form onSubmit={handleSubmit} className="w-full max-w-sm bg-white dark:bg-slate-800 rounded-xl shadow-2xl p-8 space-y-4">
        <div className="text-center">
          <div className="text-4xl mb-2">📝</div>
          <h1 className="text-xl font-bold">Crear cuenta</h1>
        </div>
        {error && <p className="text-sm text-red-500 bg-red-50 p-2 rounded">{error}</p>}
        {success && <p className="text-sm text-green-600 bg-green-50 p-2 rounded">{success}</p>}
        <div>
          <label className="block text-sm font-medium mb-1">Nombre</label>
          <input type="text" value={name} onChange={(e) => setName(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700" required />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Email</label>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700" required />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Contraseña</label>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700" required minLength={6} />
        </div>
        <button type="submit" disabled={loading}
          className="w-full py-2 px-4 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 font-medium">
          {loading ? 'Creando...' : 'Crear cuenta'}
        </button>
        <p className="text-xs text-center text-slate-500">
          ¿Ya tienes cuenta? <Link to="/login" className="text-blue-500 hover:underline">Inicia sesión</Link>
        </p>
      </form>
    </div>
  )
}
