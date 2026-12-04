import { Component, DestroyRef, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { TuiIcon, TuiRoot } from '@taiga-ui/core';
import { TuiTabs } from '@taiga-ui/kit';
import { Api } from './api';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, TuiRoot, TuiIcon, TuiTabs],
  template: `
    <tui-root>
      <header class="kit-topbar">
        <div class="kit-brand">
          <img src="favicon.svg" alt="" />
          <div>
            <h1>Headscale</h1>
            <p>
              @if (api.error(); as err) { {{ err }} }
              @else { {{ api.nodes().length }} dispositivos · {{ api.online() }} conectados ahora }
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
      </header>
      <main class="kit-main"><router-outlet /></main>
    </tui-root>
  `,
})
export class App {
  protected api = inject(Api);
  protected readonly tabs = [
    { path: '/dispositivos', label: 'Dispositivos', icon: '@tui.laptop' },
    { path: '/llaves', label: 'Llaves', icon: '@tui.key-round' },
    { path: '/usuarios', label: 'Usuarios', icon: '@tui.users' },
  ];

  constructor() {
    this.api.loadNodes();
    const t = setInterval(() => { if (!document.hidden) this.api.loadNodes(); }, 15000);
    inject(DestroyRef).onDestroy(() => clearInterval(t));
  }
}
