// Espace employé. La saisie des opérations arrive à l'étape 3.
import { useAuth } from '../../auth/contexte'
import { Carte, Message } from '../../composants/ui'

export default function AccueilEmploye() {
  const { utilisateur } = useAuth()
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Bonjour {utilisateur.prenom}</h1>
      <Carte titre="Ma caisse">
        <Message type="info">La saisie des dépôts et retraits sera disponible à l&apos;étape 3.</Message>
      </Carte>
    </div>
  )
}
