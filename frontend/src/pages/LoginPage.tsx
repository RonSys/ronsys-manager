import { useState, FormEvent } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

export function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [need2FA, setNeed2FA] = useState(false)
  const [tempToken, setTempToken] = useState('')
  const [code2FA, setCode2FA] = useState('')
  const { login, verify2FA } = useAuth()
  const navigate = useNavigate()

  async function handleLogin(e: FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res = await login(email, password)
      if (res.need_2fa) {
        setNeed2FA(true)
        setTempToken(res.temp_token || '')
      } else {
        navigate('/dashboard')
      }
    } catch (err: any) {
      setError(err.message || 'Error al iniciar sesión')
    } finally {
      setLoading(false)
    }
  }

  async function handle2FA(e: FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await verify2FA(code2FA, tempToken)
      navigate('/dashboard')
    } catch (err: any) {
      setError(err.message || 'Código inválido')
    } finally {
      setLoading(false)
    }
  }

  if (need2FA) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-900 to-slate-800">
        <form onSubmit={handle2FA} className="w-full max-w-sm bg-white dark:bg-slate-800 rounded-xl shadow-2xl p-8 space-y-4">
          <div className="text-center">
            <div className="text-4xl mb-2">🔐</div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white">Verificación en dos pasos</h1>
            <p className="text-sm text-slate-500 mt-1">Ingresa el código de tu app de autenticación</p>
          </div>
          {error && <p className="text-sm text-red-500 bg-red-50 dark:bg-red-900/20 p-2 rounded">{error}</p>}
          <input
            type="text"
            inputMode="numeric"
            autoFocus
            value={code2FA}
            onChange={(e) => setCode2FA(e.target.value)}
            placeholder="000000"
            className="w-full text-center text-2xl tracking-widest px-3 py-3 border rounded-lg dark:bg-slate-700 dark:border-slate-600"
            maxLength={6}
            required
          />
          <button type="submit" disabled={loading}
            className="w-full py-2 px-4 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 font-medium">
            {loading ? 'Verificando...' : 'Verificar'}
          </button>
        </form>
      </div>
    )
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-900 to-slate-800">
      <form onSubmit={handleLogin} className="w-full max-w-sm bg-white dark:bg-slate-800 rounded-xl shadow-2xl p-8 space-y-4">
        <div className="text-center">
          <div className="text-4xl mb-2">⚡</div>
          <h1 className="text-xl font-bold text-slate-900 dark:text-white">RonSys Manager</h1>
          <p className="text-sm text-slate-500 mt-1">Panel de administración central</p>
        </div>
        {error && <p className="text-sm text-red-500 bg-red-50 dark:bg-red-900/20 p-2 rounded">{error}</p>}
        <div>
          <label className="block text-sm font-medium mb-1">Email</label>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600" required />
        </div>
        <div>
          <label className="block text-sm font-medium mb-1">Contraseña</label>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
            className="w-full px-3 py-2 border rounded-lg dark:bg-slate-700 dark:border-slate-600" required />
        </div>
        <button type="submit" disabled={loading}
          className="w-full py-2 px-4 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 font-medium">
          {loading ? 'Entrando...' : 'Entrar'}
        </button>
        <p className="text-xs text-center text-slate-500">
          ¿No tienes cuenta? <Link to="/register" className="text-blue-500 hover:underline">Regístrate</Link>
        </p>
      </form>
    </div>
  )
}
