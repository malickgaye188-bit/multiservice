// Mise en page commune : barre du haut + menu selon le rôle.
// Sur téléphone, le menu est une barre défilante sous l'en-tête.
import { NavLink, Outlet } from 'react-router'
import { useAuth } from '../auth/contexte'

const MENUS = {
  EMPLOYE: [
    { vers: '/caisse', libelle: 'Ma caisse', fin: true },
    { vers: '/caisse/prets', libelle: 'Prêts' },
    { vers: '/compte', libelle: 'Mon compte' },
  ],
  GERANT: [
    { vers: '/admin', libelle: 'Tableau de bord', fin: true },
    { vers: '/admin/operations', libelle: 'Transactions' },
    { vers: '/admin/bilans', libelle: 'Bilans' },
    { vers: '/admin/controles', libelle: 'Contrôles' },
    { vers: '/admin/clients', libelle: 'Clients et prêts' },
    { vers: '/admin/employes', libelle: 'Employés' },
    { vers: '/compte', libelle: 'Mon compte' },
  ],
  ADMIN: [
    { vers: '/admin', libelle: 'Tableau de bord', fin: true },
    { vers: '/admin/operations', libelle: 'Transactions' },
    { vers: '/admin/bilans', libelle: 'Bilans' },
    { vers: '/admin/controles', libelle: 'Contrôles' },
    { vers: '/admin/clients', libelle: 'Clients et prêts' },
    { vers: '/admin/services', libelle: 'Services' },
    { vers: '/admin/employes', libelle: 'Employés' },
    { vers: '/compte', libelle: 'Mon compte' },
  ],
}

export default function Coquille() {
  const { utilisateur, deconnecter } = useAuth()
  return (
    <div className="min-h-dvh">
      <header className="bg-marque text-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-2 px-4 py-3">
          <div className="min-w-0">
            <p className="font-bold">Multiservice</p>
            <p className="truncate text-sm opacity-90">
              {utilisateur.prenom} {utilisateur.nom} · {utilisateur.role_libelle}
              {utilisateur.point_de_vente_nom && ` · ${utilisateur.point_de_vente_nom}`}
            </p>
          </div>
          <button onClick={() => deconnecter()} className="shrink-0 rounded-lg px-3 py-2 text-sm ring-1 ring-white/50 hover:bg-white/10">
            Déconnexion
          </button>
        </div>
        <nav className="mx-auto flex max-w-5xl gap-1 overflow-x-auto px-2 pb-2" aria-label="Menu principal">
          {MENUS[utilisateur.role].map((m) => (
            <NavLink key={m.vers} to={m.vers} end={m.fin}
              className={({ isActive }) =>
                `whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${isActive ? 'bg-white text-marque' : 'text-white/90 hover:bg-white/10'}`}>
              {m.libelle}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto max-w-5xl p-4">
        <Outlet />
      </main>
    </div>
  )
}
