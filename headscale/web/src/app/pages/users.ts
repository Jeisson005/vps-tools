import { Component, inject, signal } from '@angular/core';
import { TuiLoader } from '@taiga-ui/core';
import { TuiTable } from '@taiga-ui/addon-table';
import { Api, User } from '../api';
import { Ui, dateTime } from '../kit/ui';

@Component({
  selector: 'app-users',
  imports: [TuiLoader, TuiTable],
  template: `
    <tui-loader [loading]="loading()" [overlay]="true">
      <div class="kit-table-wrap">
        <table tuiTable size="m">
          <thead><tr><th tuiTh>ID</th><th tuiTh>Usuario</th><th tuiTh>Creado</th></tr></thead>
          <tbody>
            @for (u of users(); track u.id) {
              <tr><td tuiTd class="kit-muted">{{ u.id }}</td><td tuiTd><strong>{{ u.name }}</strong></td><td tuiTd>{{ dateTime(u.createdAt) }}</td></tr>
            } @empty {
              <tr><td tuiTd colspan="3" class="kit-empty">Sin usuarios.</td></tr>
            }
          </tbody>
        </table>
      </div>
    </tui-loader>
  `,
})
export class UsersPage {
  private api = inject(Api);
  private ui = inject(Ui);
  protected readonly dateTime = dateTime;
  protected users = signal<User[]>([]);
  protected loading = signal(true);

  constructor() { this.load(); }

  async load(): Promise<void> {
    try { this.users.set(await this.api.users()); } catch (e) { this.ui.error('Usuarios', e); } finally { this.loading.set(false); }
  }
}
