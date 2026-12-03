# 🚪 VPN Gateways (VPNs de terceros publicadas en tu Headscale)

Conecta el VPS a VPNs ajenas (universidad, empresas, clientes) y publica sus redes internas en tu malla de **Headscale**. Desde tu laptop, tu celular o Sofía llegas a los sistemas internos de esa red **sin instalar su cliente VPN** en cada dispositivo. Tu tráfico normal no pasa por ahí: solo las redes que publicas.

```text
 tu laptop / celular ──(Headscale)──► vpngw-unad ──(VPN de la UNAD)──► 10.x.x.x interno
                                      │ un contenedor:
                                      │  • cliente VPN (tun0 / wg0)
                                      │  • nodo Tailscale "vpn-unad" que publica GW_ROUTES
```

* **Un contenedor por VPN** (`vpngw-<nombre>`): el cliente VPN y el nodo Tailscale viven juntos. Si cualquiera de los dos se cae, el contenedor se reinicia completo y vuelve solo.
* **Tipos soportados:** OpenVPN (`.ovpn`), OpenConnect (Cisco AnyConnect, FortiGate/FortiClient, GlobalProtect, Pulse/Ivanti, F5, Array) y WireGuard.
* **Split tunnel siempre:** el gateway solo enruta por la VPN las redes indicadas. Aunque la VPN empuje "todo por aquí", se ignora (salvo `VPN_FULL_TUNNEL=yes`), para que el nodo siga hablando con Headscale por internet.
* **El lado remoto solo ve al gateway:** el tráfico de tus dispositivos sale con la IP de VPN del gateway (SNAT).
* **Credenciales fuera de Git:** cada VPN vive en `instances/<nombre>/` (ignorado por Git: `.env`, `.ovpn`, estado de Tailscale).

---

## 🚀 Agregar una VPN

```bash
cd ~/vps-tools/vpn-gateways
./scripts/new.sh unad openvpn            # o: openconnect | wireguard
```

1. Pon el archivo que te dieron:
   * OpenVPN → `instances/unad/config/client.ovpn`
   * WireGuard → `instances/unad/config/wg0.conf`
   * OpenConnect → no lleva archivo: `VPN_SERVER` y `VPN_PROTOCOL` en el `.env`
2. Edita `instances/unad/.env`:
   * `VPN_USER` / `VPN_PASSWORD` si la VPN pide usuario.
   * `GW_ROUTES`: las redes internas que quieres alcanzar (ej. `10.20.0.0/16`). Pídelas al administrador o míralas en `status.sh` tras conectar.
   * `VPN_ROUTES`: normalmente igual a `GW_ROUTES` (vacío = las rutas que empuja la VPN).
   * `VPN_HEALTH_HOST` (opcional): una IP interna que responda ping, para el healthcheck.
3. Arranca:
   ```bash
   ./scripts/up.sh unad
   ```
   La primera vez genera una llave de un solo uso en Headscale (`tag:bridge`, 1 h, nunca se guarda en disco). Las rutas privadas (`10/8`, `172.16/12`, `192.168/16`) se aprueban solas por `headscale/config/acl.json`.

En tus dispositivos no hay que hacer nada más que tener **"Use Tailscale subnets" / `--accept-routes`** activado (ya lo está en la laptop).

---

## 🌎 VPN comercial como salida a internet (Windscribe, etc.)

Para **navegar con la IP de otra ubicación** (no para entrar a una red interna):

```bash
./scripts/new.sh ws-bogota wireguard
cp Windscribe-Bogota-....conf instances/ws-bogota/config/wg0.conf && chmod 600 instances/ws-bogota/config/wg0.conf
# en instances/ws-bogota/.env:  GW_ROUTES=   GW_EXIT_NODE=yes   VPN_HEALTH_HOST=1.1.1.1
./scripts/up.sh ws-bogota
```

* Windscribe: **Generador de configuraciones → WireGuard**, una ubicación por archivo, **un par de claves nuevo por ubicación**, puerto 443.
* El gateway aparece como **exit node** `vpn-ws-bogota` (aprobado solo: `tag:exit-node`). En la app de Tailscale: *Exit node → vpn-ws-bogota*; en Linux: `tailscale set --exit-node=vpn-ws-bogota` (vacío para quitarlo).
* Todo el tráfico del gateway, IPv4 e IPv6, y su DNS van por la VPN.
* **Latencia:** el tráfico va dispositivo → VPS → ubicación de la VPN. Si el VPS está lejos de ti y de la ubicación, se suman los dos trayectos.

### Proxy de salida para apps del servidor (Steel)

Con `GW_EXIT_PROXY=yes` y `GW_PROXY_PORT=<puerto>` el gateway corre además un proxy HTTP/HTTPS (tinyproxy) cuyo tráfico **y DNS** salen por la VPN. Se publica solo en `172.17.0.1:<puerto>` (bridge de Docker): lo alcanzan los contenedores del servidor, nunca internet. Steel lo usa por sesión: `steel-session create <url> --via <nombre>` (ver `ai-assistant/steel`).

| Gateway | Proxy |
|---|---|
| `ws-bogota` | `http://172.17.0.1:18081` |
| `ws-secundaria` | `http://172.17.0.1:18082` |

---

## 🛠️ Operación

| Tarea | Comando |
|---|---|
| Estado de todas / una | `./scripts/status.sh [nombre]` |
| Reiniciar / aplicar cambios del `.env` | `./scripts/up.sh <nombre>` |
| Detener | `./scripts/down.sh <nombre>` |
| Logs | `docker logs -f vpngw-<nombre>` |
| Borrar del todo | `./scripts/down.sh <nombre>`, `docker exec headscale headscale nodes delete -i <id>` y `rm -rf instances/<nombre>` |

---

## ⚠️ Límites y notas

* **2FA / OTP / login por navegador (SAML):** el modo no interactivo no puede responder un segundo factor. Si la VPN lo exige en cada conexión, hay que ver el caso (algunas permiten certificados o tokens de app).
* **Redes que chocan:** si dos VPN usan el mismo rango, publica solo subredes concretas en cada `GW_ROUTES`. Evita también rangos que choquen con redes Docker del VPS (`172.17-31.x`).
* **DNS interno:** los nombres internos de la VPN (ej. `intranet.unad.local`) no se resuelven aún desde tus dispositivos; usa IPs, o agrega un split DNS en la config de Headscale.
* **Reglas de uso:** confirma que la organización permite dejar su VPN conectada en un servidor y usarla desde tus dispositivos.
* **Firewall:** no abre puertos entrantes. El contenedor solo sale hacia la VPN y hacia Headscale.
