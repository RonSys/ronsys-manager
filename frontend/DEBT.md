# 🚧 Deuda Técnica: Migrar de Jinja2 a React

> **Prioridad:** Media-Alta
> **Estado:** Pendiente
> **Impacto:** UX, mantenibilidad, escalabilidad

## Problema

Actualmente el frontend del Manager usa **Jinja2 Templates** (server-rendered) con TailwindCSS inyectado en HTML. Esto funciona pero tiene limitaciones:

- ❌ Sin reactivity (cada acción recarga la página)
- ❌ Estado en el servidor (no hay SPA)
- ❌ Difícil de mantener a medida que crece
- ❌ UX pobre comparado con React/Vue
- ❌ Acopla frontend con backend (mismo deploy)

## Solución propuesta

Migrar a **React + Vite** (mismo stack que el IaaS-RonSys web):

```
frontend/                   ← Código React aquí
├── src/
│   ├── components/
│   ├── pages/
│   ├── hooks/
│   ├── services/
│   └── App.tsx
├── public/
├── package.json
├── vite.config.ts
└── Dockerfile
```

## Endpoints a cubrir

| Ruta actual (Jinja2) | Componente React propuesto |
|----------------------|--------------------------|
| `/login` | `LoginPage.tsx` |
| `/login/2fa` | `TwoFactorPage.tsx` |
| `/register` | `RegisterPage.tsx` |
| `/dashboard` | `DashboardPage.tsx` |
| `/admin/*` | `AdminPanel.tsx` (varias subrutas) |
| `/containers/*` | `ContainerManager.tsx` |
| `/projects/*` | `ProjectManager.tsx` |

## API necesaria

El backend FastAPI ya expone endpoints JSON. Solo falta:
- Añadir headers CORS si el frontend se sirve separado
- Migrar de cookies JWT a `Authorization: Bearer` header
- Mantener endpoints existentes (no romper compatibilidad)

## Progreso

- [ ] Setup inicial (Vite + React Router + Tailwind)
- [ ] Login + 2FA
- [ ] Dashboard
- [ ] Admin panel
- [ ] Container manager
- [ ] Project manager
- [ ] Tests E2E (Playwright)
- [ ] Deploy: servir build estático desde nginx
