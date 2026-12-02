// Étape 1 : page d'accueil temporaire qui vérifie la liaison avec l'API Django.
// Les espaces employé et administrateur arrivent aux étapes suivantes.
import { useEffect, useState } from 'react'
import { formatMontant } from './lib/format'

const API = import.meta.env.VITE_API_URL ?? ''

export default function App() {
  const [etat, setEtat] = useState('verification')

  useEffect(() => {
    fetch(`${API}/api/sante/`)
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(() => setEtat('ok'))
      .catch(() => setEtat('erreur'))
  }, [])

  const libelles = {
    verification: ['Vérification…', 'text-slate-600'],
    ok: ['✔ API et base de données joignables', 'text-positif'],
    erreur: ['✖ API injoignable : lancez le serveur Django', 'text-negatif'],
  }
  const [texte, couleur] = libelles[etat]

  return (
    <main className="mx-auto max-w-md p-4">
      <header className="rounded-2xl bg-marque p-6 text-white">
        <h1 className="text-2xl font-bold">Multiservice</h1>
        <p className="opacity-90">Dépôts, retraits et bilans — tous les services au même endroit.</p>
      </header>
      <section className="mt-4 rounded-2xl bg-white p-6 shadow-sm">
        <h2 className="font-semibold">État de la plateforme</h2>
        <p className={`mt-2 font-medium ${couleur}`} role="status">{texte}</p>
        <p className="mt-4 text-sm text-slate-500">Exemple de format : {formatMontant(124800)}</p>
      </section>
    </main>
  )
}
