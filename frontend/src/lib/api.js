// Client HTTP unique pour parler à l'API Django.
// - envoie le cookie de session (credentials: 'include') ;
// - ajoute le jeton anti-CSRF exigé par Django sur les requêtes qui écrivent ;
// - transforme les erreurs en exceptions lisibles (message en français).

const BASE = import.meta.env.VITE_API_URL ?? ''

function lireCookie(nom) {
  const ligne = document.cookie.split('; ').find((c) => c.startsWith(`${nom}=`))
  return ligne ? decodeURIComponent(ligne.split('=')[1]) : null
}

export class ErreurApi extends Error {
  constructor(statut, donnees) {
    super(messageErreur(statut, donnees))
    this.statut = statut
    this.donnees = donnees ?? {}
  }
}

/** Extrait un message lisible d'une réponse d'erreur Django REST Framework. */
function messageErreur(statut, donnees) {
  if (donnees?.detail) return donnees.detail
  if (donnees && typeof donnees === 'object') {
    const premier = Object.values(donnees)[0]
    if (Array.isArray(premier)) return premier[0]
    if (typeof premier === 'string') return premier
  }
  if (statut === 0) return 'Réseau indisponible. Vérifiez la connexion.'
  return `Erreur ${statut}`
}

export async function api(chemin, { methode = 'GET', corps } = {}) {
  const enTetes = { Accept: 'application/json' }
  if (corps !== undefined) enTetes['Content-Type'] = 'application/json'
  if (methode !== 'GET') {
    let jeton = lireCookie('csrftoken')
    if (!jeton) {
      await fetch(`${BASE}/api/auth/csrf/`, { credentials: 'include' })
      jeton = lireCookie('csrftoken')
    }
    enTetes['X-CSRFToken'] = jeton
  }

  let reponse
  try {
    reponse = await fetch(`${BASE}/api${chemin}`, {
      method: methode,
      headers: enTetes,
      credentials: 'include',
      body: corps !== undefined ? JSON.stringify(corps) : undefined,
    })
  } catch {
    throw new ErreurApi(0)
  }
  const donnees = reponse.status === 204 ? null : await reponse.json().catch(() => null)
  if (!reponse.ok) throw new ErreurApi(reponse.status, donnees)
  return donnees
}
