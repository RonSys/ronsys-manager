export interface Project {
  key: string
  name: string
  status: string
  type: string
  url: string
  containers: Container[]
}

export interface Container {
  id: string
  name: string
  image: string
  status: string
  ports: string
  uptime: string
}

export interface User {
  id: number
  email: string
  name: string
  role: string
  is_admin: boolean
}

export interface WhitelistIP {
  ip: string
  label: string
  added_at: string
}

export interface AuditLog {
  id: number
  user_email: string
  action: string
  detail: string
  ip: string
  created_at: string
}
