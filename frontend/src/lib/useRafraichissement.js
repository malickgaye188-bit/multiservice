// Recharge des données toutes les N secondes, tant que l'onglet est visible.
// (Onglet caché = pas de requêtes inutiles ; au retour, mise à jour immédiate.)
import { useCallback, useEffect, useRef, useState } from 'react'

export function useRafraichissement(charger, secondes) {
  const [majLe, setMajLe] = useState(null)
  const [erreur, setErreur] = useState('')
  const enCours = useRef(false)

  const actualiser = useCallback(async () => {
    if (enCours.current) return
    enCours.current = true
    try {
      await charger()
      setMajLe(new Date())
      setErreur('')
    } catch (e) {
      setErreur(e.message)
    } finally {
      enCours.current = false
    }
  }, [charger])

  useEffect(() => {
    Promise.resolve().then(actualiser)
    if (!secondes) return undefined
    const minuteur = setInterval(() => {
      if (document.visibilityState === 'visible') actualiser()
    }, secondes * 1000)
    const auRetour = () => document.visibilityState === 'visible' && actualiser()
    document.addEventListener('visibilitychange', auRetour)
    return () => { clearInterval(minuteur); document.removeEventListener('visibilitychange', auRetour) }
  }, [actualiser, secondes])

  return { majLe, erreur, actualiser }
}
