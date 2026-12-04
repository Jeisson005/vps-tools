import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TuiButton, TuiDialog, TuiInput, TuiLabel, TuiTextfield } from '@taiga-ui/core';
import { TuiBadge, TuiButtonLoading, TuiProgress, TuiSegmented, TuiTextarea } from '@taiga-ui/kit';
import { TuiCheckbox } from '@taiga-ui/core';
import { TuiTable } from '@taiga-ui/addon-table';
import { Api, DiagResult } from '../api';
import { Ui } from '../kit/ui';

const CATS = ['', 'Core', 'Mensajería', 'Redes Sociales', 'IA & Dev', 'Streaming', 'Gaming', 'Adulto', 'Personalizado'];

@Component({
  selector: 'app-blocked',
  imports: [FormsModule, TuiButton, TuiDialog, TuiInput, TuiLabel, TuiTextfield, TuiBadge, TuiButtonLoading, TuiProgress, TuiSegmented, TuiTextarea, TuiCheckbox, TuiTable],
  template: `
    <p class="kit-muted intro">Qué sitios bloquea tu proveedor (DNS, TCP, TLS/SNI) y reglas de SwitchyOmega solo para los bloqueados.</p>
    <div class="kit-toolbar">
      <tui-segmented size="s" [activeItemIndex]="cat()" (activeItemIndexChange)="cat.set($event)" class="cats">
        @for (c of cats; track c) { <button type="button">{{ c || 'Todos' }}</button> }
      </tui-segmented>
    </div>
    <div class="kit-toolbar">
      <form class="row" (ngSubmit)="single()">
        <tui-textfield tuiTextfieldSize="m"><input tuiInput name="sd" [(ngModel)]="one" placeholder="probar-dominio.com" /></tui-textfield>
        <button tuiButton size="m" type="submit" appearance="secondary" [disabled]="!one.trim()">Probar</button>
      </form>
      <span class="kit-spacer"></span>
      <button tuiButton size="m" iconStart="@tui.radar" [loading]="running()" (click)="runAll()">Diagnóstico completo</button>
    </div>

    <section class="kit-card export">
      <div class="row">
        <strong>Reglas SwitchyOmega</strong>
        <span tuiBadge [appearance]="blockedCount() ? 'negative' : 'positive'">{{ blockedCount() }} bloqueados</span>
        <span class="kit-spacer"></span>
        <label tuiLabel class="check"><input tuiCheckbox type="checkbox" [(ngModel)]="adult" /> Incluir sitios +18</label>
        <button tuiButton size="s" iconStart="@tui.clipboard" (click)="openRules()">Ver y copiar reglas</button>
        <button tuiButton size="s" appearance="secondary" iconStart="@tui.download" (click)="download()">Descargar .txt</button>
      </div>
    </section>

    @if (running()) { <progress tuiProgressBar size="xs" class="prog"></progress> }

    <div class="kit-table-wrap">
      <table tuiTable size="s">
        <thead><tr><th tuiTh>Servicio</th><th tuiTh>Categoría</th><th tuiTh>IP</th><th tuiTh>DNS</th><th tuiTh>TCP 443</th><th tuiTh>TLS/SNI</th><th tuiTh>HTTP</th><th tuiTh>Latencia</th><th tuiTh>Veredicto</th></tr></thead>
        <tbody>
          @for (r of filtered(); track r.domain) {
            <tr>
              <td tuiTd><strong>{{ r.name }}</strong><div class="kit-small kit-muted">{{ r.domain }}</div></td>
              <td tuiTd class="kit-muted">{{ r.category }}</td>
              <td tuiTd class="kit-mono kit-small">{{ r.ip }}</td>
              <td tuiTd><span tuiBadge [appearance]="r.dns === 'OK' ? 'positive' : 'negative'">{{ r.dns }}</span></td>
              <td tuiTd><span tuiBadge [appearance]="r.tcp === 'OK' ? 'positive' : 'negative'">{{ r.tcp }}</span></td>
              <td tuiTd><span tuiBadge [appearance]="r.tls === 'OK' ? 'positive' : r.tls === 'DPI_RESET' ? 'warning' : 'negative'">{{ r.tls === 'DPI_RESET' ? 'DPI reset' : r.tls }}</span></td>
              <td tuiTd><span tuiBadge [appearance]="r.http_code !== '000' ? 'positive' : 'negative'">{{ r.http_code !== '000' ? r.http_code : '—' }}</span></td>
              <td tuiTd class="kit-mono kit-small">{{ r.latency_ms }} ms</td>
              <td tuiTd><span tuiBadge [appearance]="r.verdict === 'LIBRE' ? 'positive' : r.verdict === 'BLOQUEO_DPI' ? 'warning' : 'negative'">{{ r.verdict === 'BLOQUEO_DPI' ? 'Bloqueo DPI/SNI' : r.verdict === 'LIBRE' ? 'Libre' : r.verdict }}</span></td>
            </tr>
          } @empty {
            <tr><td tuiTd colspan="9" class="kit-empty">{{ results().length ? 'No hay dominios en esta categoría.' : 'Pulsa «Diagnóstico completo» para analizar tu conexión.' }}</td></tr>
          }
        </tbody>
      </table>
    </div>

    <ng-template [(tuiDialog)]="rulesOpen" [tuiDialogOptions]="{ label: 'Reglas SwitchyOmega · ' + rules().count + ' dominios', size: 'm' }">
      <p class="kit-small kit-muted">Pégalas en <strong>Edit source code</strong> del perfil <code>auto switch</code> de ZeroOmega / SwitchyOmega.</p>
      <tui-textfield><textarea tuiTextarea class="kit-mono" [ngModel]="rules().text" [readOnly]="true"></textarea></tui-textfield>
      <div class="row dlg">
        <button tuiButton size="s" iconStart="@tui.copy" (click)="ui.copy(rules().text)">Copiar</button>
        <button tuiButton size="s" appearance="secondary" iconStart="@tui.download" (click)="download()">Descargar .txt</button>
      </div>
    </ng-template>
  `,
  styles: [`.intro { margin-top: 0; } .row { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; } .export { margin-bottom: 1rem; padding: 0.875rem 1rem; }
    .check { display: flex; gap: 0.5rem; align-items: center; } .prog { margin-bottom: 0.75rem; } .dlg { margin-top: 0.75rem; } .cats { flex-wrap: wrap; }`],
})
export class BlockedPage {
  private api = inject(Api);
  protected ui = inject(Ui);
  protected readonly cats = CATS;
  protected cat = signal(0);
  protected results = signal<DiagResult[]>([]);
  protected running = signal(false);
  protected one = '';
  protected adult = false;
  protected rulesOpen = false;

  protected filtered = computed(() => {
    const c = CATS[this.cat()];
    return c ? this.results().filter((r) => r.category?.toLowerCase() === c.toLowerCase()) : this.results();
  });
  protected blockedCount = computed(() => this.results().filter((r) => r.verdict && r.verdict !== 'LIBRE').length);
  protected rules = signal({ text: '', count: 0 });

  async runAll(): Promise<void> {
    this.running.set(true);
    try { this.results.set(await this.api.diagnose()); } catch (e) { this.ui.error('Diagnóstico', e); } finally { this.running.set(false); }
  }

  async single(): Promise<void> {
    const d = this.one.trim();
    if (!d) return;
    try {
      const r = await this.api.diagnoseSingle(d);
      this.results.update((list) => [r, ...list.filter((x) => x.domain.toLowerCase() !== r.domain.toLowerCase())]);
      this.ui.toast(`${r.domain}: ${r.verdict === 'LIBRE' ? 'libre' : r.verdict}`, r.verdict === 'LIBRE' ? 'positive' : 'warning');
    } catch (e) { this.ui.error('Prueba', e); }
  }

  private build(): { text: string; count: number } {
    const set = new Set<string>();
    for (const r of this.results()) {
      if (!r.verdict || r.verdict === 'LIBRE' || r.verdict === 'OK') continue;
      if (!this.adult && r.category?.toLowerCase() === 'adulto') continue;
      if (r.domain && !/^\d+$/.test(r.domain.replace(/\./g, ''))) set.add(r.domain);
    }
    const sorted = [...set].sort();
    const lines = ['[SwitchyOmega Conditions]', '@with result', ''];
    for (const d of sorted) { lines.push(`*.${d} +proxy`); if (!d.startsWith('web.')) lines.push(`${d} +proxy`); }
    lines.push('', '* +direct', '');
    return { text: lines.join('\n'), count: sorted.length };
  }

  async openRules(): Promise<void> {
    if (!this.results().length) { this.ui.toast('Ejecutando el diagnóstico para obtener los bloqueados…', 'info'); await this.runAll(); }
    this.rules.set(this.build());
    this.rulesOpen = true;
  }

  download(): void {
    const r = this.build();
    if (!r.count) { this.ui.toast('No se detectaron sitios bloqueados', 'positive'); return; }
    const url = URL.createObjectURL(new Blob([r.text], { type: 'text/plain;charset=utf-8' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: 'switchyomega-bloqueados.txt' });
    a.click();
    URL.revokeObjectURL(url);
    this.ui.toast(`Archivo con ${r.count} sitios bloqueados descargado`, 'positive');
  }
}
