import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'vpn' },
  { path: 'vpn', loadComponent: () => import('./pages/vpn').then((m) => m.VpnPage), title: 'VPN · Cliente' },
  { path: 'proxy', loadComponent: () => import('./pages/proxy').then((m) => m.ProxyPage), title: 'Proxy · Cliente' },
  { path: 'diagnostico', loadComponent: () => import('./pages/deep').then((m) => m.DeepPage), title: 'Diagnóstico · Cliente' },
  { path: 'bloqueos', loadComponent: () => import('./pages/blocked').then((m) => m.BlockedPage), title: 'Bloqueos · Cliente' },
  { path: 'config', loadComponent: () => import('./pages/config').then((m) => m.ConfigPage), title: 'Configuración · Cliente' },
  { path: '**', redirectTo: 'vpn' },
];
