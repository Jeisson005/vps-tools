import { Component, inject } from '@angular/core';
import { TuiButton } from '@taiga-ui/core';
import { TuiBadge } from '@taiga-ui/kit';
import { Api } from '../api';
import { Ui } from '../kit/ui';

@Component({
  selector: 'app-proxy',
  imports: [TuiButton, TuiBadge],
  template: `
    <p class="kit-muted intro">Proxy SOCKS5 nativo de tailscaled en <code>127.0.0.1:1080</code>: desvía solo los dominios que elijas (split tunneling) sin tocar el resto de tu internet.</p>
    @if (api.status(); as s) {
      <div class="kit-grid-2">
        <section class="kit-card">
          <div class="kit-card-head">
            <h3>Estado en vivo</h3>
            <span tuiBadge [appearance]="s.proxy_listening ? 'positive' : 'neutral'">{{ s.proxy_listening ? 'Activo (:1080)' : 'Inactivo' }}</span>
          </div>
          <dl class="kit-facts"><dt>Dirección</dt><dd class="kit-mono">127.0.0.1:1080 (SOCKS5)</dd><dt>Motor</dt><dd>tailscaled</dd></dl>
          <div class="row">
            <button tuiButton size="s" [disabled]="!!s.proxy_listening" (click)="set(true)">Activar ahora</button>
            <button tuiButton size="s" appearance="secondary-destructive" [disabled]="!s.proxy_listening" (click)="set(false)">Desactivar</button>
          </div>
        </section>
        <section class="kit-card">
          <div class="kit-card-head">
            <h3>Inicio automático</h3>
            <span tuiBadge [appearance]="s.proxy_autostart ? 'positive' : 'neutral'">{{ s.proxy_autostart ? 'Habilitado' : 'Deshabilitado' }}</span>
          </div>
          <dl class="kit-facts"><dt>Configuración</dt><dd class="kit-mono">/etc/default/tailscaled</dd><dt>Puerto</dt><dd class="kit-mono">:1080</dd></dl>
          <div class="row">
            <button tuiButton size="s" [disabled]="!!s.proxy_autostart" (click)="set(true)">Habilitar al iniciar</button>
            <button tuiButton size="s" appearance="secondary-destructive" [disabled]="!s.proxy_autostart" (click)="set(false)">Deshabilitar</button>
          </div>
        </section>
      </div>
    }
    <section class="kit-card spaced">
      <div class="kit-card-head"><h3>Extensión ZeroOmega / SwitchyOmega</h3><span tuiBadge appearance="info">Split tunneling por el VPS</span></div>
      <p class="kit-small">Para que ciertos dominios salgan con la IP del VPS mientras la laptop sigue en modo malla, usa como proxy:</p>
      <div class="code"><code>100.64.0.4:1080 (SOCKS5)</code><button tuiButton size="xs" appearance="secondary" iconStart="@tui.copy" (click)="ui.copy('100.64.0.4:1080')">Copiar</button></div>
      <p class="kit-small kit-muted">En el perfil <strong>Auto Switch</strong> asigna al proxy los dominios a desviar (p. ej. <code>*.netflix.com</code>); el resto navega directo. La pestaña <strong>Bloqueos</strong> genera estas reglas para los sitios que tu proveedor bloquea.</p>
    </section>
  `,
  styles: [`.intro { margin-top: 0; } .row { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 1rem; } .spaced { margin-top: 1rem; }
    .code { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; padding: 0.5rem 0.75rem; background: var(--tui-background-base); border: 1px solid var(--tui-border-normal); border-radius: 0.5rem; font-family: var(--kit-mono); }`],
})
export class ProxyPage {
  protected api = inject(Api);
  protected ui = inject(Ui);

  async set(enabled: boolean): Promise<void> {
    try {
      const r = await this.api.proxy(enabled);
      if (r?.success === false) this.ui.toast(r.error || 'Falló', 'negative');
      else this.ui.toast(`Proxy SOCKS5 ${enabled ? 'activado' : 'desactivado'}`, 'positive');
    } catch (e) {
      this.ui.error('Proxy', e);
    }
    setTimeout(() => this.api.refreshStatus(), 800);
  }
}
