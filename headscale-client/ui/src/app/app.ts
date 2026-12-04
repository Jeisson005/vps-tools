import { Component, DestroyRef, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { TuiIcon, TuiRoot } from '@taiga-ui/core';
import { TuiBadge, TuiTabs } from '@taiga-ui/kit';
import { Api } from './api';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, TuiRoot, TuiIcon, TuiBadge, TuiTabs],
  template: `
    <tui-root>
      <header class="kit-topbar">
        <div class="kit-brand">
          <img src="favicon.svg" alt="" />
          <div>
            <h1>Cliente VPN</h1>
            <p>
              @if (api.error(); as err) { {{ err }} }
              @else if (api.status(); as s) { {{ s.connected ? (s.hostname + ' · ' + s.ipv4) : 'Desconectado' }} }
              @else { Cargando… }
            </p>
          </div>
        </div>
        <nav class="kit-nav">
          <tui-tabs>
            @for (t of tabs; track t.path) {
              <a tuiTab [routerLink]="t.path" routerLinkActive><tui-icon [icon]="t.icon" />&nbsp;{{ t.label }}</a>
            }
          </tui-tabs>
        </nav>
        <div class="kit-actions">
          @if (api.status(); as s) {
            <span tuiBadge [appearance]="s.connected ? (s.mode === 'full' ? 'info' : 'positive') : 'negative'">
              {{ s.connected ? (s.mode === 'full' ? 'Túnel completo' : 'Malla') : 'VPN apagada' }}
            </span>
          }
        </div>
      </header>
      <main class="kit-main"><router-outlet /></main>
    </tui-root>
  `,
})
export class App {
  protected api = inject(Api);
  protected readonly tabs = [
    { path: '/vpn', label: 'VPN', icon: '@tui.shield' },
    { path: '/proxy', label: 'Proxy', icon: '@tui.split' },
    { path: '/diagnostico', label: 'Diagnóstico', icon: '@tui.microscope' },
    { path: '/bloqueos', label: 'Bloqueos', icon: '@tui.ban' },
    { path: '/config', label: 'Configuración', icon: '@tui.settings' },
  ];

  constructor() {
    this.api.refreshStatus();
    const t = setInterval(() => { if (!document.hidden) this.api.refreshStatus(); }, 8000);
    inject(DestroyRef).onDestroy(() => clearInterval(t));
  }
}
