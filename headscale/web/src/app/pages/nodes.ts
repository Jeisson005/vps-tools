import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TuiButton, TuiDialog, TuiHint, TuiInput, TuiLabel, TuiTextfield } from '@taiga-ui/core';
import { TuiBadge, TuiButtonLoading } from '@taiga-ui/kit';
import { TuiTable } from '@taiga-ui/addon-table';
import { Api, Node } from '../api';
import { Ui, ago, dateTime } from '../kit/ui';

@Component({
  selector: 'app-nodes',
  imports: [FormsModule, TuiButton, TuiDialog, TuiHint, TuiInput, TuiLabel, TuiTextfield, TuiBadge, TuiButtonLoading, TuiTable],
  template: `
    <div class="kit-toolbar">
      <span class="kit-small kit-muted">Equipos de la red privada WireGuard (Tailscale) controlada por Headscale.</span>
      <span class="kit-spacer"></span>
      <button tuiButton size="s" appearance="secondary" iconStart="@tui.refresh-cw" (click)="api.loadNodes()">Actualizar</button>
      <button tuiButton size="s" iconStart="@tui.plus" (click)="registerOpen = true">Registrar equipo</button>
    </div>
    <div class="kit-table-wrap">
      <table tuiTable size="m">
        <thead><tr><th tuiTh>Estado</th><th tuiTh>Nombre</th><th tuiTh>Hostname</th><th tuiTh>IP</th><th tuiTh>Usuario</th><th tuiTh>Última vez</th><th tuiTh></th></tr></thead>
        <tbody>
          @for (n of api.nodes(); track n.id) {
            <tr>
              <td tuiTd><span tuiBadge [appearance]="n.online ? 'positive' : 'neutral'">{{ n.online ? 'En línea' : 'Desconectado' }}</span></td>
              <td tuiTd><strong>{{ n.givenName || n.name }}</strong>
                @for (t of tags(n); track t) { <span tuiBadge appearance="info" class="tag">{{ t }}</span> }
              </td>
              <td tuiTd class="kit-muted">{{ n.name }}</td>
              <td tuiTd class="kit-mono">{{ n.ipAddresses?.[0] || '—' }}</td>
              <td tuiTd class="kit-muted">{{ userName(n) }}</td>
              <td tuiTd [tuiHint]="dateTime(n.lastSeen)">{{ n.online ? 'ahora' : ago(n.lastSeen) }}</td>
              <td tuiTd class="right kit-nowrap">
                <button tuiButton size="xs" appearance="secondary" (click)="openRename(n)">Renombrar</button>
                <button tuiButton size="xs" appearance="flat-destructive" (click)="remove(n)">Eliminar</button>
              </td>
            </tr>
          } @empty {
            <tr><td tuiTd colspan="7" class="kit-empty">{{ api.error() || 'No hay dispositivos registrados.' }}</td></tr>
          }
        </tbody>
      </table>
    </div>

    <ng-template [(tuiDialog)]="renameOpen" [tuiDialogOptions]="{ label: 'Renombrar dispositivo', size: 's' }">
      <form class="form" (ngSubmit)="rename()">
        <label tuiLabel>Nombre nuevo
          <tui-textfield tuiTextfieldSize="m"><input tuiInput name="name" [(ngModel)]="newName" /></tui-textfield>
        </label>
        <button tuiButton size="m" type="submit" [loading]="busy()" [disabled]="!newName.trim()">Guardar</button>
      </form>
    </ng-template>

    <ng-template [(tuiDialog)]="registerOpen" [tuiDialogOptions]="{ label: 'Registrar equipo', size: 'm' }">
      <form class="form" (ngSubmit)="register()">
        <p class="kit-small kit-muted">Pega la clave que muestra el equipo al ejecutar <code>tailscale up --login-server …</code> (empieza por <code>mkey:</code>).</p>
        <label tuiLabel>Usuario
          <tui-textfield tuiTextfieldSize="m"><input tuiInput name="user" [(ngModel)]="regUser" /></tui-textfield>
        </label>
        <label tuiLabel>Clave del equipo
          <tui-textfield tuiTextfieldSize="m"><input tuiInput name="key" [(ngModel)]="regKey" placeholder="mkey:…" class="kit-mono" /></tui-textfield>
        </label>
        <button tuiButton size="m" type="submit" [loading]="busy()" [disabled]="!regKey.trim()">Registrar</button>
      </form>
    </ng-template>
  `,
  styles: [`.right { text-align: right; } .tag { margin-left: 0.375rem; } .form { display: flex; flex-direction: column; gap: 0.75rem; }`],
})
export class NodesPage {
  protected api = inject(Api);
  private ui = inject(Ui);
  protected readonly ago = ago;
  protected readonly dateTime = dateTime;
  protected busy = signal(false);
  protected renameOpen = false;
  protected registerOpen = false;
  protected target: Node | null = null;
  protected newName = '';
  protected regUser = 'jeisson';
  protected regKey = '';

  userName(n: Node): string { return typeof n.user === 'string' ? n.user : n.user?.name || '—'; }
  tags(n: Node): string[] { return [...(n.forcedTags ?? []), ...(n.validTags ?? [])].map((t) => t.replace(/^tag:/, '')); }

  openRename(n: Node): void { this.target = n; this.newName = n.givenName || n.name; this.renameOpen = true; }

  async rename(): Promise<void> {
    const n = this.target;
    const name = this.newName.trim();
    if (!n || !name) return;
    this.busy.set(true);
    try {
      await this.api.rename(n.id, name);
      this.ui.toast(`Dispositivo renombrado a ${name}`, 'positive');
      this.renameOpen = false;
      await this.api.loadNodes();
    } catch (e) {
      this.ui.error('No se pudo renombrar', e);
    } finally {
      this.busy.set(false);
    }
  }

  async remove(n: Node): Promise<void> {
    if (!(await this.ui.confirm('Eliminar dispositivo', `¿Eliminar «${n.givenName || n.name}» de la red? Tendrá que registrarse de nuevo.`, 'Eliminar'))) return;
    try {
      await this.api.deleteNode(n.id);
      this.ui.toast('Dispositivo eliminado', 'positive');
      await this.api.loadNodes();
    } catch (e) {
      this.ui.error('No se pudo eliminar', e);
    }
  }

  async register(): Promise<void> {
    this.busy.set(true);
    try {
      await this.api.register(this.regUser.trim() || 'jeisson', this.regKey.trim());
      this.ui.toast('Dispositivo registrado', 'positive');
      this.registerOpen = false;
      this.regKey = '';
      await this.api.loadNodes();
    } catch (e) {
      this.ui.error('No se pudo registrar', e);
    } finally {
      this.busy.set(false);
    }
  }
}
