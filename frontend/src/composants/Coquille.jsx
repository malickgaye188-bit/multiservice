// Mise en page commune : barre du haut + menu selon le rôle.
// Sur téléphone, le menu est une barre défilante sous l'en-tête.
import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useAuth } from '../auth/contexte'
import { api } from '../lib/api'
import { useRafraichissement } from '../lib/useRafraichissement'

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
    { vers: '/admin/alertes', libelle: 'Alertes', compteur: true },
    { vers: '/admin/clients', libelle: 'Clients et prêts' },
    { vers: '/admin/employes', libelle: 'Employés' },
    { vers: '/compte', libelle: 'Mon compte' },
  ],
  ADMIN: [
    { vers: '/admin', libelle: 'Tableau de bord', fin: true },
    { vers: '/admin/operations', libelle: 'Transactions' },
    { vers: '/admin/bilans', libelle: 'Bilans' },
    { vers: '/admin/controles', libelle: 'Contrôles' },
    { vers: '/admin/alertes', libelle: 'Alertes', compteur: true },
    { vers: '/admin/clients', libelle: 'Clients et prêts' },
    { vers: '/admin/services', libelle: 'Services' },
    { vers: '/admin/employes', libelle: 'Employés' },
    { vers: '/admin/journal', libelle: 'Journal' },
    { vers: '/compte', libelle: 'Mon compte' },
  ],
}

/** Nombre d'alertes à traiter, affiché à côté de « Alertes » (rafraîchi toutes les 30 s). */
function useCompteurAlertes(actif) {
  const [compteur, setCompteur] = useState(null)
  const charger = useCallback(async () => {
    if (actif) setCompteur(await api('/alertes/compteur/'))
  }, [actif])
  const { actualiser } = useRafraichissement(charger, actif ? 30 : 0)
  // Une page qui traite une alerte prévient le menu pour qu'il se mette à jour tout de suite.
  useEffect(() => {
    window.addEventListener('alertes-modifiees', actualiser)
    return () => window.removeEventListener('alertes-modifiees', actualiser)
  }, [actualiser])
  return compteur
}

export default function Coquille() {
  const { utilisateur, deconnecter } = useAuth()
  const compteur = useCompteurAlertes(utilisateur.role !== 'EMPLOYE')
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
              {m.compteur && compteur?.a_traiter > 0 && (
                <span className={`ml-1 rounded-full px-1.5 text-xs font-bold ${compteur.critiques ? 'bg-red-600 text-white' : 'bg-amber-300 text-slate-900'}`}>
                  {compteur.a_traiter}<span className="sr-only"> à traiter</span>
                </span>
              )}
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
