// Changement de son propre mot de passe (tous les rôles).
import { useState } from 'react'
import { Bouton, Carte, Champ, Message } from '../composants/ui'
import { api } from '../lib/api'

export default function Compte() {
  const [ancien, setAncien] = useState('')
  const [nouveau, setNouveau] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [etat, setEtat] = useState({ type: '', texte: '', champs: {} })

  async function soumettre(e) {
    e.preventDefault()
    if (nouveau !== confirmation) {
      return setEtat({ type: 'erreur', texte: '', champs: { confirmation: 'Les deux mots de passe diffèrent.' } })
    }
    try {
      await api('/auth/mot-de-passe/', { methode: 'POST', corps: { ancien, nouveau } })
      setAncien(''); setNouveau(''); setConfirmation('')
      setEtat({ type: 'succes', texte: 'Mot de passe modifié.', champs: {} })
    } catch (err) {
      const champs = Object.fromEntries(Object.entries(err.donnees).map(([k, v]) => [k, [v].flat()[0]]))
      setEtat({ type: 'erreur', texte: champs.ancien || champs.nouveau ? '' : err.message, champs })
    }
  }

  return (
    <Carte titre="Changer mon mot de passe" className="max-w-md">
      <form onSubmit={soumettre} className="space-y-4">
        <Message type={etat.type || 'info'}>{etat.texte}</Message>
        <Champ id="ancien" libelle="Mot de passe actuel" type="password" autoComplete="current-password" required
          value={ancien} onChange={(e) => setAncien(e.target.value)} erreur={etat.champs.ancien} />
        <Champ id="nouveau" libelle="Nouveau mot de passe (8 caractères minimum)" type="password"
          autoComplete="new-password" required value={nouveau} onChange={(e) => setNouveau(e.target.value)}
          erreur={etat.champs.nouveau} />
        <Champ id="confirmation" libelle="Confirmer le nouveau mot de passe" type="password"
          autoComplete="new-password" required value={confirmation}
          onChange={(e) => setConfirmation(e.target.value)} erreur={etat.champs.confirmation} />
        <Bouton type="submit">Enregistrer</Bouton>
      </form>
    </Carte>
  )
}
