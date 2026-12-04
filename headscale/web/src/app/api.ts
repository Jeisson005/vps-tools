import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';

export interface Node {
  id: string; name: string; givenName?: string; online?: boolean; ipAddresses?: string[];
  lastSeen?: string; user?: { name?: string } | string; forcedTags?: string[]; validTags?: string[];
}
export interface PreAuthKey { id: string; key: string; reusable: boolean; ephemeral: boolean; used: boolean; expiration?: string; createdAt?: string; }
export interface User { id: string; name: string; createdAt?: string; }

// Same-origin path that nginx sends to the Headscale API with the panel key
// (added behind the panel password, never seen by the browser).
const API = '/web/api/v1';

@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient);
  readonly nodes = signal<Node[]>([]);
  readonly error = signal<string | null>(null);
  readonly online = computed(() => this.nodes().filter((n) => n.online).length);

  private get<T>(p: string) { return firstValueFrom(this.http.get<T>(API + p)); }
  private post<T>(p: string, body: unknown = {}) { return firstValueFrom(this.http.post<T>(API + p, body)); }

  async loadNodes(): Promise<void> {
    try {
      this.nodes.set((await this.get<{ nodes: Node[] }>('/node'))?.nodes ?? []);
      this.error.set(null);
    } catch (e: any) {
      this.error.set(e?.status === 401 || e?.status === 403 ? 'Sin acceso a la API de Headscale' : (e?.message ?? String(e)));
    }
  }
  rename(id: string, name: string) { return this.post(`/node/${encodeURIComponent(id)}/rename/${encodeURIComponent(name)}`); }
  deleteNode(id: string) { return firstValueFrom(this.http.delete(`${API}/node/${encodeURIComponent(id)}`)); }
  register(user: string, key: string) { return this.post(`/node/register?user=${encodeURIComponent(user)}&key=${encodeURIComponent(key)}`); }
  keys(user: string) { return this.get<{ preAuthKeys: PreAuthKey[] }>(`/preauthkey?user=${encodeURIComponent(user)}`).then((r) => r?.preAuthKeys ?? []); }
  createKey(user: string) {
    return this.post<{ preAuthKey: PreAuthKey }>('/preauthkey', { user, reusable: true, ephemeral: false, expiration: '2126-08-08T00:00:00Z' });
  }
  users() { return this.get<{ users: User[] }>('/user').then((r) => r?.users ?? []); }
}
