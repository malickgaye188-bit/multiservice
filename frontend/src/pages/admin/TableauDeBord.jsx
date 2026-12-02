// Tableau de bord administrateur. Les chiffres en direct arrivent à l'étape 6.
import { Link } from 'react-router'
import { useAuth } from '../../auth/contexte'
import { Carte, Message } from '../../composants/ui'

export default function TableauDeBord() {
  const { utilisateur } = useAuth()
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Tableau de bord</h1>
      {utilisateur.role === 'ADMIN' && !utilisateur.totp_active && (
        <Message type="erreur">La double authentification n&apos;est pas active sur ce compte.</Message>
      )}
      <Carte titre="Vue d'ensemble">
        <Message type="info">Caisse, soldes et bénéfices en temps réel : étape 6.</Message>
        <Link to="/admin/employes" className="mt-4 inline-block font-semibold text-marque underline">
          Gérer les employés →
        </Link>
      </Carte>
    </div>
  )
}
