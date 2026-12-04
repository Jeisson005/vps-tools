import { Component, inject, signal } from '@angular/core';
import { TuiButton, TuiLoader } from '@taiga-ui/core';
import { TuiBadge, TuiButtonLoading } from '@taiga-ui/kit';
import { TuiTable } from '@taiga-ui/addon-table';
import { Api, PreAuthKey } from '../api';
import { Ui, dateTime } from '../kit/ui';

@Component({
  selector: 'app-keys',
  imports: [TuiButton, TuiLoader, TuiBadge, TuiButtonLoading, TuiTable],
  template: `
    <div class="kit-toolbar">
      <span class="kit-small kit-muted">Llaves de preautenticación del usuario <strong>jeisson</strong>: registran un equipo sin aprobarlo a mano.</span>
      <span class="kit-spacer"></span>
      <button tuiButton size="s" iconStart="@tui.plus" [loading]="creating()" (click)="create()">Nueva llave reutilizable</button>
    </div>
    <tui-loader [loading]="loading()" [overlay]="true">
      <div class="kit-table-wrap">
        <table tuiTable size="m">
          <thead><tr><th tuiTh>ID</th><th tuiTh>Llave</th><th tuiTh>Tipo</th><th tuiTh>Estado</th><th tuiTh>Vence</th><th tuiTh></th></tr></thead>
          <tbody>
            @for (k of keys(); track k.id) {
              <tr>
                <td tuiTd class="kit-muted">{{ k.id }}</td>
                <td tuiTd class="kit-mono key">{{ k.key }}</td>
                <td tuiTd>{{ k.reusable ? 'Reutilizable' : '1 uso' }}{{ k.ephemeral ? ' · efímera' : '' }}</td>
                <td tuiTd><span tuiBadge [appearance]="expired(k) ? 'neutral' : k.used && !k.reusable ? 'warning' : 'positive'">{{ expired(k) ? 'Vencida' : k.used && !k.reusable ? 'Usada' : 'Activa' }}</span></td>
                <td tuiTd class="kit-nowrap">{{ k.expiration ? dateTime(k.expiration) : 'Permanente' }}</td>
                <td tuiTd class="right"><button tuiButton size="xs" appearance="secondary" iconStart="@tui.copy" (click)="ui.copy(k.key)">Copiar</button></td>
              </tr>
            } @empty {
              <tr><td tuiTd colspan="6" class="kit-empty">No hay llaves.</td></tr>
            }
          </tbody>
        </table>
      </div>
    </tui-loader>
  `,
  styles: [`.right { text-align: right; } .key { word-break: break-all; }`],
})
export class KeysPage {
  private api = inject(Api);
  protected ui = inject(Ui);
  protected readonly dateTime = dateTime;
  protected keys = signal<PreAuthKey[]>([]);
  protected loading = signal(true);
  protected creating = signal(false);

  constructor() { this.load(); }

  expired(k: PreAuthKey): boolean { return !!k.expiration && new Date(k.expiration).getTime() < Date.now(); }

  async load(): Promise<void> {
    try { this.keys.set(await this.api.keys('jeisson')); } catch (e) { this.ui.error('Llaves', e); } finally { this.loading.set(false); }
  }

  async create(): Promise<void> {
    this.creating.set(true);
    try {
      await this.api.createKey('jeisson');
      this.ui.toast('Nueva llave creada', 'positive');
      await this.load();
    } catch (e) {
      this.ui.error('No se pudo crear la llave', e);
    } finally {
      this.creating.set(false);
    }
  }
}
