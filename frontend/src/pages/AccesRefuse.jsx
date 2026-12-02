import { Link } from 'react-router'
import { accueilPour, useAuth } from '../auth/contexte'
import { Carte } from '../composants/ui'

export default function AccesRefuse() {
  const { utilisateur } = useAuth()
  return (
    <main className="mx-auto max-w-md p-4">
      <Carte titre="⛔ Accès refusé">
        <p className="text-slate-700">Cette page est réservée à un autre profil. La tentative n&apos;a donné accès à aucune donnée.</p>
        <Link to={accueilPour(utilisateur)} className="mt-4 inline-block font-semibold text-marque underline">
          Retour à mon espace
        </Link>
      </Carte>
    </main>
  )
}
