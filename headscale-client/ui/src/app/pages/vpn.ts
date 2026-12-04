import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TuiButton, TuiDataList, TuiLabel, TuiTextfield } from '@taiga-ui/core';
import { TuiBadge, TuiButtonLoading, TuiChevron, TuiDataListWrapper, TuiSelect } from '@taiga-ui/kit';
import { Api, Ok } from '../api';
import { Ui } from '../kit/ui';

@Component({
  selector: 'app-vpn',
  imports: [FormsModule, TuiButton, TuiDataList, TuiLabel, TuiTextfield, TuiBadge, TuiButtonLoading, TuiChevron, TuiDataListWrapper, TuiSelect],
  template: `
    @if (api.status(); as s) {
      <div class="kit-grid-2">
        <section class="kit-card">
          <div class="kit-card-head">
            <h3>Estado de la VPN</h3>
            <span tuiBadge [appearance]="s.connected ? 'positive' : 'negative'">{{ s.connected ? 'Conectada' : (s.backend_state === 'Stopped' || !s.backend_state ? 'Desconectada' : s.backend_state) }}</span>
          </div>
          <dl class="kit-facts">
            <dt>IP VPN</dt><dd class="kit-mono">{{ s.connected ? s.ipv4 : '—' }}</dd>
            <dt>Hostname</dt><dd>{{ s.hostname || '—' }}</dd>
            <dt>Modo</dt><dd>{{ !s.connected ? 'Desconectado' : s.mode === 'full' ? 'Túnel completo (exit node)' : 'Malla (mesh)' }}</dd>
            <dt>Salida</dt><dd class="kit-mono">{{ s.connected ? (s.exit_node_ip || 'Ninguna (malla)') : '—' }}</dd>
          </dl>
          <div class="row">
            <button tuiButton size="s" iconStart="@tui.power" [disabled]="s.connected" [loading]="busy() === 'connect'" (click)="run('connect')">Conectar</button>
            <button tuiButton size="s" appearance="secondary-destructive" [disabled]="!s.connected" [loading]="busy() === 'disconnect'" (click)="run('disconnect')">Desconectar</button>
          </div>
        </section>

        <section class="kit-card">
          <div class="kit-card-head">
            <h3>Modo de enrutamiento</h3>
            <span tuiBadge [appearance]="s.mode === 'full' ? 'info' : 'neutral'">{{ s.mode === 'full' ? 'Túnel completo' : 'Malla' }}</span>
          </div>
          <label tuiLabel>Nodo de salida para el túnel completo
            <tui-textfield tuiChevron tuiTextfieldSize="m">
              <input tuiSelect [ngModel]="exitLabel()" (ngModelChange)="exitLabel.set($event)" />
              <tui-data-list-wrapper *tuiDropdown [items]="exitLabels()" />
            </tui-textfield>
          </label>
          <p class="kit-small kit-muted">
            <strong>Malla:</strong> red privada entre tus equipos; internet sale directo por tu ISP.<br />
            <strong>Túnel completo:</strong> todo el tráfico de internet sale cifrado por el nodo elegido.
          </p>
          <div class="row">
            <button tuiButton size="s" [appearance]="s.mode !== 'full' && s.connected ? 'primary' : 'secondary'" [disabled]="!s.connected" [loading]="busy() === 'mesh'" (click)="mode('mesh')">Modo malla</button>
            <button tuiButton size="s" [appearance]="s.mode === 'full' ? 'primary' : 'secondary'" [disabled]="!s.connected" [loading]="busy() === 'full'" (click)="mode('full')">Túnel completo</button>
          </div>
        </section>
      </div>

      <section class="kit-card spaced">
        <div class="kit-card-head">
          <h3>Inicio automático con Linux</h3>
          <span tuiBadge [appearance]="s.vpn_autostart ? 'positive' : 'neutral'">{{ s.vpn_autostart ? 'Habilitado' : 'Inicio manual' }}</span>
        </div>
        <p class="kit-small kit-muted">Servicio del sistema <code>tailscaled.service</code>.</p>
        <div class="row">
          <button tuiButton size="s" [disabled]="!!s.vpn_autostart" (click)="autostart(true)">Habilitar al iniciar</button>
          <button tuiButton size="s" appearance="secondary-destructive" [disabled]="!s.vpn_autostart" (click)="autostart(false)">Deshabilitar</button>
        </div>
      </section>

      <section class="kit-card spaced">
        <div class="kit-card-head">
          <h3>Equipos en la malla</h3>
          <span tuiBadge appearance="neutral">{{ (s.peers || []).length }} dispositivos</span>
        </div>
        @for (p of s.peers || []; track p.ip) {
          <div class="peer">
            <span><strong>{{ p.name }}</strong> <span class="kit-small kit-muted">{{ p.os }}</span></span>
            <span class="peer-right">
              @if (p.offers_exit) { <span tuiBadge appearance="info">Exit node</span> }
              <span class="kit-mono kit-small">{{ p.ip }}</span>
              <span tuiBadge [appearance]="p.online ? 'positive' : 'neutral'">{{ p.online ? 'En línea' : 'Desconectado' }}</span>
            </span>
          </div>
        } @empty {
          <p class="kit-muted">No se detectaron otros equipos.</p>
        }
      </section>
    }
  `,
  styles: [`.row { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 1rem; } .spaced { margin-top: 1rem; }
    .peer { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: 0.5rem 0; border-top: 1px solid var(--tui-border-normal); flex-wrap: wrap; }
    .peer-right { display: flex; gap: 0.5rem; align-items: center; }`],
})
export class VpnPage {
  protected api = inject(Api);
  private ui = inject(Ui);
  protected busy = signal<string | null>(null);
  protected exitLabels = computed(() => {
    const nodes = this.api.status()?.exit_nodes ?? [];
    return nodes.length ? nodes.map((n) => `${n.name} (${n.ip})${n.online ? '' : ' · desconectado'}`) : ['vps-server (100.64.0.4)'];
  });
  protected exitLabel = signal('');

  private exitIp(): string {
    const label = this.exitLabel() || this.exitLabels()[0];
    return label.match(/\(([\d.]+)\)/)?.[1] ?? '100.64.0.4';
  }

  private async act(key: string, fn: () => Promise<Ok>, done: string): Promise<void> {
    this.busy.set(key);
    try {
      const r = await fn();
      if (r?.success === false) this.ui.toast(r.output || r.error || 'Falló', 'negative');
      else this.ui.toast(done, 'positive');
    } catch (e) {
      this.ui.error('Error', e);
    } finally {
      this.busy.set(null);
      setTimeout(() => this.api.refreshStatus(), 1200);
    }
  }

  run(what: 'connect' | 'disconnect'): void {
    this.act(what, () => (what === 'connect' ? this.api.connect() : this.api.disconnect()), what === 'connect' ? 'Conectando Tailscale…' : 'VPN desconectada');
  }
  mode(m: 'full' | 'mesh'): void {
    this.act(m, () => this.api.setMode(m, this.exitIp()), m === 'full' ? 'Túnel completo activado' : 'Modo malla activado');
  }
  autostart(enabled: boolean): void {
    this.act('auto', () => this.api.vpnAutostart(enabled), enabled ? 'Inicio automático habilitado' : 'Inicio automático deshabilitado');
  }
}
