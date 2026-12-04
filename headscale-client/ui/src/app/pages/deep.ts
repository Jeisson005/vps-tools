import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TuiButton, TuiHint, TuiInput, TuiNotification, TuiTextfield } from '@taiga-ui/core';
import { TuiBadge, TuiButtonLoading, TuiProgress } from '@taiga-ui/kit';
import { TuiTable } from '@taiga-ui/addon-table';
import { Api, HostEntry, Ok, RouteEntry } from '../api';
import { Ui } from '../kit/ui';

type Tag = { text: string; tone: string; title?: string };

@Component({
  selector: 'app-deep',
  imports: [FormsModule, TuiButton, TuiHint, TuiInput, TuiNotification, TuiTextfield, TuiBadge, TuiButtonLoading, TuiProgress, TuiTable],
  templateUrl: './deep.html',
  styles: [`.search { display: flex; gap: 0.75rem; max-width: 44rem; } .grow { flex: 1; }
    .sec { margin-top: 1rem; } .row { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
    .rec { display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; align-items: center; }
    .hops { margin-top: 0.75rem; padding-top: 0.5rem; border-top: 1px solid var(--tui-border-normal); word-break: break-all; }
    .tags { display: flex; gap: 0.25rem; flex-wrap: wrap; } .right { text-align: right; } .muted-head { margin: 0 0 0.5rem; }`],
})
export class DeepPage {
  private api = inject(Api);
  private ui = inject(Ui);
  protected domain = '';
  protected running = signal(false);
  protected data = signal<any | null>(null);
  protected hosts = signal<HostEntry[]>([]);
  protected routes = signal<RouteEntry[]>([]);

  constructor() { this.loadLists(); }

  async loadLists(): Promise<void> {
    try {
      const [h, r] = await Promise.all([this.api.hosts(), this.api.routes()]);
      this.hosts.set(h); this.routes.set(r);
    } catch (e) { this.ui.error('Listas', e); }
  }

  async run(): Promise<void> {
    const d = this.domain.trim();
    if (!d) return;
    this.running.set(true);
    try {
      this.data.set(await this.api.deepDiagnose(d));
    } catch (e) {
      this.ui.error('Diagnóstico profundo', e);
    } finally {
      this.running.set(false);
    }
  }

  rec(): { tone: string; title: string; desc: string; pin: boolean; route: boolean; connect: boolean } {
    const d = this.data();
    const a = d?.analysis ?? {};
    switch (a.recommended_action) {
      case 'CONNECT_VPN': return { tone: 'warning', title: `Falla de acceso local en ${d.domain} (VPN desconectada)`, desc: a.message, pin: false, route: false, connect: true };
      case 'ENROUTE_VPN': return { tone: 'warning', title: `Bloqueo detectado en ${d.domain}`, desc: a.message || 'No responde por tu conexión local, pero sí por el VPS.', pin: true, route: true, connect: false };
      case 'SOLUCIONADO': return { tone: 'positive', title: `Bloqueo solucionado en ${d.domain}`, desc: a.message || 'El dominio o sus IPs ya van por la VPN.', pin: false, route: false, connect: false };
    }
    if (a.local_working && (a.vpn_working || !d.vpn_connected)) {
      return { tone: 'positive', title: `Sin bloqueo de red en ${d.domain}`, desc: a.message || 'Responde bien por tu conexión directa.', pin: false, route: false, connect: false };
    }
    return { tone: 'negative', title: `Falla de conectividad en ${d.domain}`, desc: a.message || 'El sitio no responde.', pin: false, route: false, connect: false };
  }

  hops(h: any): string {
    return h?.redirects?.length > 1 ? h.redirects.map((r: any) => `[${r.status_code}] ${r.url}`).join('  →  ') : 'Ninguno (respuesta directa)';
  }

  ping(t: any): Tag { return t.ping?.success ? { text: `${t.ping.avg_rtt_ms} ms`, tone: 'positive' } : { text: '100% pérdida', tone: 'negative' }; }
  tcp(p: any, port: number): Tag { return p?.success ? { text: `${port}: ${p.latency_ms} ms`, tone: 'positive' } : { text: `${port}: ✕`, tone: 'negative' }; }
  tls(t: any): Tag {
    if (t.tls_local?.status === 'OK') return { text: `OK (${t.tls_local.latency_ms} ms)`, tone: 'positive' };
    if (t.tls_local?.status === 'DPI_RESET') return { text: 'DPI reset', tone: 'warning' };
    return { text: 'Falla', tone: 'negative' };
  }
  localHttp(t: any): Tag {
    const h = t.local_http;
    if (h?.success && h.status_code !== 0) return { text: `HTTP ${h.status_code} (${h.latency_ms} ms)`, tone: 'positive' };
    const err: string = h?.error || '';
    const text = /TLS|SSL|alert internal error/.test(err) ? 'Error TLS/SSL' : /Connection reset|104/.test(err) ? 'DPI reset' : '000 timeout';
    return { text, tone: 'negative', title: err };
  }
  vpsHttp(t: any): Tag {
    if (!this.data()?.vpn_connected) return { text: 'VPN apagada', tone: 'neutral' };
    const h = t.vps_http;
    return h?.success && h.status_code !== 0 ? { text: `HTTP ${h.status_code} (${h.latency_ms} ms)`, tone: 'positive' } : { text: h?.error || '000 falla', tone: 'negative' };
  }
  verdict(t: any): Tag {
    if (t.is_routed || t.verdict === 'SOLUCIONADO_ENRUTADA') return { text: 'Enrutada por VPN', tone: 'positive' };
    const map: Record<string, Tag> = {
      ACCESIBLE_LOCAL: { text: 'Accesible local', tone: 'positive' }, FALLA_LOCAL: { text: 'Falla local', tone: 'negative' },
      BLOQUEADA_LOCAL: { text: 'Bloqueada local', tone: 'negative' }, INACCESIBLE_AMBOS: { text: 'Inaccesible', tone: 'warning' },
    };
    return map[t.verdict] ?? { text: 'Libre en ambos', tone: 'positive' };
  }

  private async act(fn: () => Promise<Ok>, ok: string, rerun = true): Promise<void> {
    try {
      const r = await fn();
      if (r?.success === false) { this.ui.toast(r.error || r.message || 'Falló', 'negative'); return; }
      this.ui.toast(ok, 'positive');
      await this.loadLists();
      if (rerun && this.data()) await this.run();
    } catch (e) { this.ui.error('Error', e); }
  }

  connect(): void { this.act(() => this.api.connect(), 'Conectando la VPN…'); }
  pin(ip?: string): void {
    const d = this.data(); const target = ip || d?.best_working_ip;
    if (!d || !target) { this.ui.toast('No hay una IP óptima para fijar', 'warning'); return; }
    this.act(() => this.api.pinHost(d.domain, target), `${d.domain} fijado a ${target} y enrutado por la VPN`);
  }
  routeAll(): void {
    const d = this.data();
    if (!d?.ips_to_route?.length) { this.ui.toast('No hay IPs válidas para enrutar', 'warning'); return; }
    this.act(() => this.api.addRoutes(d.domain, d.ips_to_route), `${d.ips_to_route.length} IPs enrutadas por tailscale0`, false);
  }
  routeOne(ip: string): void { this.act(() => this.api.addRoutes(this.data().domain, [ip]), `Ruta ${ip}/32 aplicada`); }

  async unpin(h: HostEntry): Promise<void> {
    if (await this.ui.confirm('Quitar fijación', `¿Eliminar la fijación de ${h.domain} en /etc/hosts?`, 'Quitar')) this.act(() => this.api.deleteHost(h.domain), 'Fijación eliminada');
  }
  async clearHosts(): Promise<void> {
    if (await this.ui.confirm('Limpiar /etc/hosts', '¿Eliminar TODAS las fijaciones que gestiona esta herramienta?', 'Limpiar')) this.act(() => this.api.clearHosts(), '/etc/hosts limpio');
  }
  async unroute(r: RouteEntry): Promise<void> {
    if (await this.ui.confirm('Quitar ruta', `¿Eliminar la ruta ${r.ip}/32?`, 'Quitar')) this.act(() => this.api.deleteRoute(r.ip), `Ruta ${r.ip} eliminada`, false);
  }
  async clearRoutes(): Promise<void> {
    if (await this.ui.confirm('Limpiar rutas', '¿Eliminar TODAS las rutas inyectadas por la herramienta?', 'Limpiar')) this.act(() => this.api.clearRoutes(), 'Rutas eliminadas', false);
  }
}
