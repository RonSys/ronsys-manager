import { Link, useLocation } from 'react-router-dom'

const navItems = [
  { href: '/dashboard', label: 'Dashboard', icon: '📊' },
  { href: '/admin', label: 'Admin', icon: '⚙️' },
  { href: '/admin/whitelist', label: 'Whitelist', icon: '🛡️' },
  { href: '/admin/audit', label: 'Auditoría', icon: '📋' },
]

export function Sidebar() {
  const location = useLocation()

  return (
    <aside className="w-56 bg-slate-800 min-h-screen flex flex-col">
      <div className="p-4 font-bold text-lg text-white border-b border-slate-700">
        ⚡ RonSys Manager
      </div>
      <nav className="flex-1 px-2 py-4 space-y-1">
        {navItems.map((item) => {
          const active = location.pathname === item.href
          return (
            <Link
              key={item.href}
              to={item.href}
              className={`flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors ${
                active
                  ? 'bg-slate-700 text-white'
                  : 'text-slate-300 hover:bg-slate-700 hover:text-white'
              }`}
            >
              <span>{item.icon}</span>
              <span>{item.label}</span>
            </Link>
          )
        })}
      </nav>
    </aside>
  )
}
