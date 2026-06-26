# Historias Gherkin — RonSys Manager

> Test Plan para migración a React + Playwright E2E

---

## 🏠 HU-001: Landing Page

```gherkin
Feature: Landing Page
  As a: Visitante anónimo
  Want: Ver la landing page del Manager
  So that: Pueda conocer el sistema y acceder al login

  Scenario: Visitante accede a la raíz
    Given soy un visitante sin autenticar
    When navego a "/"
    Then veo el título "RonSys Manager"
    And veo un botón o enlace para iniciar sesión
    And veo indicadores de estado del sistema

  Scenario: Login redirige al dashboard
    Given estoy en la landing page
    When hago clic en "Iniciar sesión"
    Then soy redirigido a "/login"
```

---

## 🔐 HU-002: Autenticación (Login + 2FA)

```gherkin
Feature: Autenticación
  As a: Usuario registrado
  Want: Iniciar sesión con credenciales válidas
  So that: Pueda acceder al dashboard y administrar proyectos

  Scenario: Login con credenciales válidas (sin 2FA)
    Given tengo una cuenta activa sin 2FA habilitado
    When ingreso email y contraseña correctos
    Then recibo un token JWT
    And soy redirigido al dashboard

  Scenario: Login con credenciales inválidas
    Given tengo una cuenta activa
    When ingreso email o contraseña incorrectos
    Then veo un mensaje de error "Credenciales inválidas"
    And permanezco en la página de login

  Scenario: Login con 2FA habilitado
    Given tengo 2FA habilitado en mi cuenta
    When ingreso email y contraseña correctos
    Then veo el formulario de verificación 2FA
    When ingreso un código TOTP válido
    Then soy autenticado y redirigido al dashboard

  Scenario: Código 2FA inválido
    Given estoy en el paso de verificación 2FA
    When ingreso un código TOTP incorrecto
    Then veo un mensaje de error "Código inválido"

  Scenario: Logout
    Given estoy autenticado en el dashboard
    When hago clic en "Cerrar sesión"
    Then mi sesión se cierra
    And soy redirigido al login

  Scenario: Acceso no autenticado al dashboard
    Given no tengo sesión activa
    When intento acceder a "/dashboard"
    Then soy redirigido a "/login"
```

---

## 📋 HU-003: Dashboard

```gherkin
Feature: Dashboard
  As a: Usuario autenticado
  Want: Ver el estado de todos los proyectos del ecosistema
  So that: Pueda monitorear y controlar los servicios

  Background:
    Given estoy autenticado como usuario con acceso a proyectos

  Scenario: Dashboard muestra proyectos permitidos
    When accedo al dashboard
    Then veo una lista de proyectos con su nombre y estado
    And cada proyecto muestra sus contenedores asociados

  Scenario: Usuario no admin ve solo sus proyectos
    Given soy un usuario sin rol admin
    When accedo al dashboard
    Then solo veo los proyectos a los que tengo acceso asignado

  Scenario: Admin ve todos los proyectos
    Given soy un usuario admin
    When accedo al dashboard
    Then veo todos los proyectos del sistema
```

---

## 🐳 HU-004: Control de Contenedores

```gherkin
Feature: Control de Contenedores Docker
  As a: Usuario autenticado
  Want: Iniciar, detener y reiniciar contenedores
  So that: Pueda gestionar los servicios del ecosistema

  Background:
    Given estoy autenticado en el dashboard
    And veo la lista de proyectos

  Scenario: Iniciar contenedor
    When hago clic en "Iniciar" sobre un contenedor detenido
    Then el sistema ejecuta docker start
    And veo la confirmación "Container started"
    And el estado del contenedor se actualiza a "running"

  Scenario: Detener contenedor
    When hago clic en "Detener" sobre un contenedor activo
    Then el sistema ejecuta docker stop
    And veo la confirmación "Container stopped"

  Scenario: Reiniciar contenedor
    When hago clic en "Reiniciar" sobre un contenedor activo
    Then el sistema ejecuta docker restart
    And veo la confirmación "Container restarted"

  Scenario: Contenedor no encontrado
    When intento operar sobre un contenedor que no existe
    Then recibo un error 404 "Container not found"

  Scenario: Usuario sin acceso no puede controlar contenedores
    Given no tengo acceso al proyecto
    When intento iniciar/detener/reiniciar su contenedor
    Then recibo un error 403 de acceso denegado
```

---

## 📝 HU-005: Logs de Contenedores

```gherkin
Feature: Logs de Contenedores
  As a: Usuario autenticado
  Want: Ver los logs de un contenedor específico
  So that: Pueda diagnosticar problemas

  Scenario: Ver logs de contenedor existente
    Given estoy autenticado y tengo acceso al proyecto
    When solicito ver los logs de un contenedor
    Then veo las últimas líneas del log
    And el contenido incluye timestamps y mensajes del contenedor

  Scenario: Logs de contenedor inexistente
    When solicito logs de un contenedor que no existe
    Then recibo un error 404
```

---

## 👑 HU-006: Panel Admin

```gherkin
Feature: Panel de Administración
  As a: Usuario con rol admin
  Want: Gestionar usuarios, proyectos y whitelist
  So that: Pueda administrar el ecosistema centralizadamente

  Background:
    Given soy un usuario admin autenticado

  Scenario: Admin ve lista de usuarios
    When accedo al panel de administración
    Then veo todos los usuarios registrados
    And cada usuario muestra su nombre, email y rol

  Scenario: Asignar/quitar rol admin
    When selecciono un usuario y cambio su rol
    Then el usuario obtiene o pierde privilegios de admin
    And la acción queda registrada en auditoría

  Scenario: Asignar proyecto a usuario
    When selecciono un usuario y le asigno un proyecto
    Then el usuario obtiene acceso a ese proyecto
    And puede verlo en su dashboard

  Scenario: Revocar acceso a proyecto
    When selecciono un usuario y le revoco un proyecto
    Then el usuario pierde acceso a ese proyecto
    And ya no lo ve en su dashboard

  Scenario: Usuario no admin no puede acceder a /admin
    Given soy un usuario sin rol admin
    When intento acceder a /admin
    Then recibo un error 403 de acceso denegado
```

---

## 🛡️ HU-007: IP Whitelist

```gherkin
Feature: IP Whitelist
  As a: Usuario admin
  Want: Gestionar la lista blanca de IPs
  So that: Pueda controlar quién accede al manager

  Background:
    Given soy un usuario admin autenticado

  Scenario: Ver IPs autorizadas
    When accedo a la whitelist
    Then veo la lista de IPs permitidas con su etiqueta y fecha

  Scenario: Agregar IP a la whitelist
    When ingreso una dirección IP y una etiqueta
    Then la IP se agrega a la whitelist
    And nginx se recarga automáticamente

  Scenario: Eliminar IP de la whitelist
    When elimino una IP de la whitelist
    Then la IP se remueve
    And nginx se recarga automáticamente
```

---

## 🔐 HU-008: 2FA (Autenticación en Dos Factores)

```gherkin
Feature: Configuración 2FA
  As a: Usuario autenticado
  Want: Habilitar o deshabilitar 2FA en mi cuenta
  So that: Pueda proteger mi acceso con doble factor

  Scenario: Configurar 2FA
    When accedo a configuración de 2FA
    Then veo un código QR y un secreto para mi app de autenticación
    When escaneo el QR e ingreso un código válido
    Then 2FA queda habilitado en mi cuenta

  Scenario: Deshabilitar 2FA
    Given tengo 2FA habilitado
    When ingreso mi código actual para deshabilitarlo
    Then 2FA se desactiva
    And puedo iniciar sesión solo con contraseña
```

---

## 📋 HU-009: Auditoría

```gherkin
Feature: Registro de Auditoría
  As a: Usuario admin
  Want: Ver el historial de acciones en el sistema
  So that: Pueda auditar quién hizo qué y cuándo

  Scenario: Ver log de auditoría
    Given soy admin autenticado
    When accedo al panel de auditoría
    Then veo una tabla con fecha, usuario, acción, detalle e IP
    And los registros están ordenados del más reciente al más antiguo
```

---

## ⚡ HU-010: Health Check

```gherkin
Feature: Health Check
  As a: Sistema de monitoreo (Docker healthcheck)
  Want: Verificar que el servicio está operativo
  So that: Docker pueda mantener el estado del contenedor

  Scenario: Health endpoint responde OK
    When se consulta GET /health
    Then la respuesta es HTTP 200
    And el body contiene {"status": "ok", "app": "RonSys Manager"}

  Scenario: Health endpoint en contenedor
    Given el contenedor manager está corriendo
    Then Docker healthcheck recibe HTTP 200
    And el contenedor se reporta como "healthy"
```
