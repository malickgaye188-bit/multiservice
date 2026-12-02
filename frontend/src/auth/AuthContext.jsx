// État de connexion partagé par toute l'application.
// Contient aussi la DÉCONNEXION AUTOMATIQUE après inactivité : si aucune
// action (clic, touche, toucher d'écran) pendant N minutes, on déconnecte.
// Le serveur applique la même règle de son côté (la session expire).
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { AuthContext } from './contexte'

const EVENEMENTS_ACTIVITE = ['pointerdown', 'keydown', 'touchstart', 'scroll']

export function AuthProvider({ children }) {
  const [utilisateur, setUtilisateur] = useState(null)
  const [chargement, setChargement] = useState(true)
  const [inactiviteMinutes, setInactiviteMinutes] = useState(30)
  const [messageSortie, setMessageSortie] = useState('')
  const minuteur = useRef(null)

  // Au démarrage : demande au serveur qui est connecté.
  useEffect(() => {
    api('/auth/moi/')
      .then((r) => {
        setUtilisateur(r.utilisateur)
        setInactiviteMinutes(r.inactivite_minutes)
      })
      .catch(() => setUtilisateur(null))
      .finally(() => setChargement(false))
  }, [])

  const deconnecter = useCallback(async (message = '') => {
    try {
      await api('/auth/deconnexion/', { methode: 'POST' })
    } finally {
      setUtilisateur(null)
      setMessageSortie(message)
    }
  }, [])

  // Minuteur d'inactivité, relancé à chaque action de l'utilisateur.
  useEffect(() => {
    if (!utilisateur) return undefined
    const relancer = () => {
      clearTimeout(minuteur.current)
      minuteur.current = setTimeout(
        () => deconnecter('Déconnecté automatiquement après inactivité.'),
        inactiviteMinutes * 60 * 1000,
      )
    }
    relancer()
    EVENEMENTS_ACTIVITE.forEach((e) => window.addEventListener(e, relancer, { passive: true }))
    return () => {
      clearTimeout(minuteur.current)
      EVENEMENTS_ACTIVITE.forEach((e) => window.removeEventListener(e, relancer))
    }
  }, [utilisateur, inactiviteMinutes, deconnecter])

  const valeur = { utilisateur, setUtilisateur, chargement, deconnecter, messageSortie, setMessageSortie }
  return <AuthContext.Provider value={valeur}>{children}</AuthContext.Provider>
}
