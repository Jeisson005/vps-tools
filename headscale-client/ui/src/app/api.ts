import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

export interface Peer { name: string; os?: string; online: boolean; ip: string; offers_exit?: boolean; }
export interface ExitNode { name: string; ip: string; online: boolean; }
export interface Status {
  connected: boolean; backend_state?: string; ipv4?: string; hostname?: string; mode?: 'full' | 'mesh' | string;
  exit_node_ip?: string; exit_nodes?: ExitNode[]; peers?: Peer[];
  proxy_listening?: boolean; proxy_autostart?: boolean; vpn_autostart?: boolean;
}
export interface Config { server_url: string; auth_key: string; hostname: string; exit_node: string; }
export interface DiagResult { name: string; domain: string; category: string; ip: string; dns: string; tcp: string; tls: string; http_code: string; latency_ms: number; verdict: string; }
export interface HostEntry { domain: string; ip: string; }
export interface RouteEntry { ip: string; domain: string; created_at: string; }
export interface CustomDomain { domain: string; name?: string; category: string; }
export interface Ok { success: boolean; message?: string; error?: string; output?: string; added?: number; cleared_count?: number; }

@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient);
  readonly status = signal<Status | null>(null);
  readonly error = signal<string | null>(null);

  private get<T>(p: string) { return firstValueFrom(this.http.get<T>('/api' + p)); }
  private post<T>(p: string, body: unknown = {}) { return firstValueFrom(this.http.post<T>('/api' + p, body)); }
  private del<T>(p: string) { return firstValueFrom(this.http.delete<T>('/api' + p)); }

  async refreshStatus(): Promise<void> {
    try { this.status.set(await this.get<Status>('/status')); this.error.set(null); }
    catch (e: any) { this.error.set(e?.message ?? String(e)); }
  }
  connect(body?: Partial<Config>) { return this.post<Ok>('/connect', body ?? {}); }
  disconnect() { return this.post<Ok>('/disconnect'); }
  setMode(mode: 'full' | 'mesh', exit_node: string) { return this.post<Ok>('/mode', { mode, exit_node }); }
  vpnAutostart(enabled: boolean) { return this.post<Ok>('/autostart/vpn', { enabled }); }
  proxy(enabled: boolean) { return this.post<Ok>('/autostart/proxy', { enabled }); }

  config() { return this.get<Config>('/config'); }
  saveConfig(c: Config) { return this.post<Ok>('/config', c); }

  customDomains() { return this.get<{ domains: CustomDomain[] }>('/custom-domains').then((r) => r?.domains ?? []); }
  addCustomDomain(domain: string) { return this.post<Ok>('/custom-domains', { domain }); }
  deleteCustomDomain(domain: string) { return this.del<Ok>(`/custom-domains/${encodeURIComponent(domain)}`); }

  deepDiagnose(domain: string) { return this.post<any>('/deep-diagnose', { domain }); }
  diagnose() { return this.get<{ results: DiagResult[] }>('/diagnose').then((r) => r?.results ?? []); }
  diagnoseSingle(domain: string) { return this.post<DiagResult>('/diagnose/single', { domain }); }

  hosts() { return this.get<{ entries: HostEntry[] }>('/hosts').then((r) => r?.entries ?? []); }
  pinHost(domain: string, ip: string) { return this.post<Ok>('/hosts', { domain, ip }); }
  deleteHost(domain: string) { return this.del<Ok>(`/hosts/${encodeURIComponent(domain)}`); }
  clearHosts() { return this.del<Ok>('/hosts'); }

  routes() { return this.get<{ routes: RouteEntry[] }>('/routes').then((r) => r?.routes ?? []); }
  addRoutes(domain: string, ips: string[]) { return this.post<Ok>('/routes', { domain, ips }); }
  deleteRoute(ip: string) { return this.del<Ok>(`/routes/${encodeURIComponent(ip)}`); }
  clearRoutes() { return this.del<Ok>('/routes'); }
}
