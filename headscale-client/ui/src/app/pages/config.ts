import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { TuiButton, TuiIcon, TuiInput, TuiLabel, TuiTextfield } from '@taiga-ui/core';
import { TuiBadge, TuiPassword } from '@taiga-ui/kit';
import { Api, Config, CustomDomain } from '../api';
import { Ui } from '../kit/ui';

@Component({
  selector: 'app-config',
  imports: [FormsModule, TuiButton, TuiIcon, TuiInput, TuiLabel, TuiTextfield, TuiBadge, TuiPassword],
  template: `
    <div class="kit-grid-2">
      <section class="kit-card">
        <div class="kit-card-head"><h3>Parámetros del cliente (.env)</h3><span tuiBadge appearance="neutral">Persistente</span></div>
        <form class="form" (ngSubmit)="save()">
          <label tuiLabel>Servidor Headscale
            <tui-textfield tuiTextfieldSize="m"><input tuiInput name="server" [(ngModel)]="cfg.server_url" placeholder="https://headscale.jeisson.top" /></tui-textfield>
          </label>
          <label tuiLabel>Llave de registro (pre-auth key)
            <tui-textfield tuiTextfieldSize="m"><input tuiInput name="key" type="password" [(ngModel)]="cfg.auth_key" placeholder="llave de preautenticación" /><tui-icon tuiPassword /></tui-textfield>
          </label>
          <div class="two">
            <label tuiLabel>Hostname del equipo
              <tui-textfield tuiTextfieldSize="m"><input tuiInput name="host" [(ngModel)]="cfg.hostname" placeholder="jeisson-laptop" /></tui-textfield>
            </label>
            <label tuiLabel>Exit node predeterminado
              <tui-textfield tuiTextfieldSize="m"><input tuiInput name="exit" [(ngModel)]="cfg.exit_node" placeholder="100.64.0.4" class="kit-mono" /></tui-textfield>
            </label>
          </div>
          <div class="row">
            <button tuiButton size="s" type="submit" appearance="secondary">Guardar</button>
            <button tuiButton size="s" type="button" (click)="saveAndConnect()">Guardar y conectar</button>
          </div>
        </form>
      </section>

      <section class="kit-card">
        <div class="kit-card-head"><h3>Dominios personalizados</h3><span tuiBadge appearance="neutral">{{ domains().length }} dominios</span></div>
        <p class="kit-small kit-muted">Se incluyen en los diagnósticos y en las reglas de bloqueos.</p>
        <form class="row" (ngSubmit)="add()">
          <tui-textfield tuiTextfieldSize="m" class="grow"><input tuiInput name="nd" [(ngModel)]="newDomain" placeholder="p. ej. passbolt.midominio.top" /></tui-textfield>
          <button tuiButton size="m" type="submit" iconStart="@tui.plus" [disabled]="!newDomain.trim()">Agregar</button>
        </form>
        <div class="list">
          @for (d of domains(); track d.domain) {
            <div class="item">
              <span><strong>{{ d.domain }}</strong> @if (d.name && d.name !== d.domain) { <span class="kit-small kit-muted">({{ d.name }})</span> }
                <span tuiBadge appearance="neutral">{{ d.category }}</span></span>
              <button tuiButton size="xs" appearance="flat-destructive" iconStart="@tui.trash-2" (click)="remove(d)">Eliminar</button>
            </div>
          } @empty { <p class="kit-muted">No hay dominios personalizados.</p> }
        </div>
      </section>
    </div>
  `,
  styles: [`.form { display: flex; flex-direction: column; gap: 0.75rem; } .two { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
    .row { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; } .grow { flex: 1; min-width: 12rem; }
    .list { margin-top: 0.75rem; max-height: 22rem; overflow: auto; }
    .item { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; padding: 0.375rem 0; border-top: 1px solid var(--tui-border-normal); }`],
})
export class ConfigPage {
  private api = inject(Api);
  private ui = inject(Ui);
  private router = inject(Router);
  protected cfg: Config = { server_url: '', auth_key: '', hostname: '', exit_node: '100.64.0.4' };
  protected domains = signal<CustomDomain[]>([]);
  protected newDomain = '';

  constructor() { this.load(); }

  async load(): Promise<void> {
    try {
      const [c, d] = await Promise.all([this.api.config(), this.api.customDomains()]);
      this.cfg = { ...c, exit_node: c.exit_node || '100.64.0.4' };
      this.domains.set(d);
    } catch (e) {
      this.ui.error('Configuración', e);
    }
  }

  async save(): Promise<boolean> {
    try {
      const r = await this.api.saveConfig(this.cfg);
      if (r?.success) { this.ui.toast('Configuración guardada', 'positive'); return true; }
      this.ui.toast(r?.message || 'No se pudo guardar', 'negative');
    } catch (e) {
      this.ui.error('Configuración', e);
    }
    return false;
  }

  async saveAndConnect(): Promise<void> {
    if (!(await this.save())) return;
    try {
      await this.api.connect({ server_url: this.cfg.server_url, auth_key: this.cfg.auth_key, hostname: this.cfg.hostname });
      this.ui.toast('Conectando con las credenciales…', 'info');
      setTimeout(() => this.api.refreshStatus(), 2000);
      this.router.navigateByUrl('/vpn');
    } catch (e) {
      this.ui.error('Conectar', e);
    }
  }

  async add(): Promise<void> {
    const domain = this.newDomain.trim();
    if (!domain) return;
    try {
      const r = await this.api.addCustomDomain(domain);
      if (r?.success) { this.newDomain = ''; this.ui.toast(`${domain} agregado`, 'positive'); this.domains.set(await this.api.customDomains()); }
      else this.ui.toast(r?.message || 'No se pudo agregar', 'negative');
    } catch (e) {
      this.ui.error('Dominio', e);
    }
  }

  async remove(d: CustomDomain): Promise<void> {
    if (!(await this.ui.confirm('Eliminar dominio', `¿Quitar ${d.domain} de los dominios personalizados?`, 'Eliminar'))) return;
    try {
      await this.api.deleteCustomDomain(d.domain);
      this.ui.toast(`${d.domain} eliminado`, 'positive');
      this.domains.set(await this.api.customDomains());
    } catch (e) {
      this.ui.error('Dominio', e);
    }
  }
}
