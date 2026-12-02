// Garde de route : n'affiche la page que si l'utilisateur a l'un des rôles
// autorisés. ATTENTION : c'est un confort d'affichage. La vraie sécurité
// est côté serveur (l'API refuse avec 403 de toute façon).
import { Navigate, Outlet, useLocation } from 'react-router'
import { useAuth } from './contexte'

export default function Protege({ roles }) {
  const { utilisateur, chargement } = useAuth()
  const lieu = useLocation()

  if (chargement) return <p className="p-6 text-slate-500">Chargement…</p>
  if (!utilisateur) return <Navigate to="/connexion" replace state={{ depuis: lieu.pathname }} />
  if (roles && !roles.includes(utilisateur.role)) return <Navigate to="/acces-refuse" replace />
  return <Outlet />
}
