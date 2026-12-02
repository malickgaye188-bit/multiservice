// Contexte d'authentification et petites fonctions associées
// (séparés du composant AuthProvider pour le rechargement à chaud de Vite).
import { createContext, useContext } from 'react'

export const AuthContext = createContext(null)

export function useAuth() {
  return useContext(AuthContext)
}

/** Page d'arrivée selon le rôle. */
export function accueilPour(utilisateur) {
  return utilisateur?.role === 'EMPLOYE' ? '/caisse' : '/admin'
}
