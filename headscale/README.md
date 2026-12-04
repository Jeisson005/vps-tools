# 🛡️ Headscale (Self-Hosted Tailscale Control Server)

Servidor de control autoalojado de código abierto para **Tailscale**, compatible con todos los clientes oficiales (Android, iOS, Windows, macOS, Linux).

---

## 🌟 Características

* **Multi-Origen:** Conexión desde cualquier dispositivo usando la app oficial de Tailscale.
* **Multi-Destino:** Puente hacia tu red doméstica, red del trabajo, túneles a contenedores con VPN o salida a internet por el VPS.
* **Multi-Modo:**
  * **Modo 1 (Split-Tunnel):** Acceso transparente a servicios privados (VNC `8444`, SSH, DBs) sin alterar tu tráfico de internet.
  * **Modo 2 (Subnet Routing):** Acceso a subredes LAN completas (ej: `192.168.1.0/24` o `10.0.0.0/8`).
  * **Modo 3 (Full-Tunnel / Exit Node):** Desvío total del tráfico para navegar de forma segura por el nodo que elijas.
* **MagicDNS:** Nombres de dominio amigables para cada dispositivo (ej: `jeisson-laptop.vpn.jeisson.top`).
* **DERP Server Embebido:** Conexión garantizada incluso detrás de firewalls restrictivos o CGNAT.
* **Panel web** (`https://<dominio>/web/`): dispositivos (renombrar, eliminar, registrar), llaves de preautenticación y usuarios.

---

## 🚀 Despliegue del Servidor

```bash
cd headscale
./scripts/start.sh
```

Puertos públicos: `443/tcp` (control + relevo DERP vía nginx) y `3478/udp` (STUN del DERP propio): debe estar en ufw (`start.sh`) y en la lista DOCKER-USER (`setup/scripts/13_docker_ufw.sh`, incluido por defecto).

### Panel web

Angular 22 + Taiga UI 5 en `web/` (mismo stack y base que los demás paneles propios). `./scripts/deploy_ui.sh` lo compila con Docker, crea una llave de API de Headscale solo para el panel y escribe `../nginx/auth/headscale_panel.secret` (ignorado por git).

Seguridad: la llave **no llega al navegador**. El vhost pide la contraseña compartida de nginx en `/web/` y en `/web/api/`, y en `/web/api/` exige la cabecera `X-Panel: 1` (CSRF), agrega `include /etc/nginx/auth/headscale_panel.secret;` y reenvía a `http://headscale:8080/api/`.

### VPS como salida a internet (exit node)

```bash
sudo ./scripts/exit_node.sh   # reenvío IPv4 + IPv6 permanente + anuncia el exit node
docker exec headscale headscale nodes approve-routes -i <id> -r 0.0.0.0/0,::/0
```

---

## 📲 Conectar Dispositivos (Clientes)

### 1. En Linux / Servidores
```bash
# Registrarse con el servidor privado
sudo tailscale up --login-server https://headscale.jeisson.top --accept-routes
```

### 2. En Windows / macOS
1. Abre la terminal / PowerShell.
2. Ejecuta:
   ```powershell
   tailscale login --login-server https://headscale.jeisson.top
   ```
3. O en la aplicación gráfica, presiona `Ctrl + Shift` mientras haces clic en el icono de Tailscale -> **Change Server** -> escribe `https://headscale.jeisson.top`.

### 3. En Android / iOS
1. Abre la app oficial de Tailscale.
2. Toca el menú de 3 puntos en la esquina superior derecha.
3. Toca **Use Custom Server** (o Cambiar Servidor).
4. Escribe: `https://headscale.jeisson.top`.
5. Pulsa **Log in** y autoriza el dispositivo con la URL que te muestre la pantalla.

---

## 🔑 Gestión Rápida de Claves y Nodos

```bash
# Ver estado, usuarios y nodos conectados
./scripts/status.sh

# Crear una llave de pre-autenticación para registrar equipos sin aprobación manual
./scripts/preauthkey.sh jeisson 30d reusable

# Registrar nodo con pre-auth key en 1 solo comando:
tailscale up --login-server https://headscale.jeisson.top --auth-key <tskey-auth-...> --accept-routes
```
