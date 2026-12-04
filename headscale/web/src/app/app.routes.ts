import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dispositivos' },
  { path: 'dispositivos', loadComponent: () => import('./pages/nodes').then((m) => m.NodesPage), title: 'Dispositivos · Headscale' },
  { path: 'llaves', loadComponent: () => import('./pages/keys').then((m) => m.KeysPage), title: 'Llaves · Headscale' },
  { path: 'usuarios', loadComponent: () => import('./pages/users').then((m) => m.UsersPage), title: 'Usuarios · Headscale' },
  { path: '**', redirectTo: 'dispositivos' },
];
