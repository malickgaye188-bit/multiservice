// Gestion des comptes du personnel.
// - Administrateur : créer, modifier, désactiver/réactiver, réinitialiser un mot de passe ou la 2FA.
// - Gérant : consultation seule (le serveur refuse de toute façon ses modifications).
import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../../auth/contexte'
import { Bouton, Carte, Champ, Message } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDate, formatTelephone } from '../../lib/format'

const VIDE = {
  username: '', first_name: '', last_name: '', telephone: '',
  role: 'EMPLOYE', point_de_vente: '', mot_de_passe: '',
}

function premierMessage(valeur) {
  return Array.isArray(valeur) ? valeur[0] : valeur
}

export default function Employes() {
  const { utilisateur: moi } = useAuth()
  const estAdmin = moi.role === 'ADMIN'
  const [comptes, setComptes] = useState([])
  const [pointsDeVente, setPointsDeVente] = useState([])
  const [formulaire, setFormulaire] = useState(null) // null = fermé ; objet = en cours
  const [erreurs, setErreurs] = useState({})
  const [message, setMessage] = useState({ type: 'info', texte: '' })

  const charger = useCallback(async () => {
    try {
      const [c, p] = await Promise.all([api('/utilisateurs/'), api('/points-de-vente/')])
      setComptes(c)
      setPointsDeVente(p)
    } catch (e) {
      setMessage({ type: 'erreur', texte: e.message })
    }
  }, [])

  useEffect(() => {
    // Chargement initial depuis l'API (système externe) : usage légitime d'un effet.
    Promise.resolve().then(charger)
  }, [charger])

  function ouvrir(compte) {
    setErreurs({})
    setFormulaire(compte
      ? { ...VIDE, ...compte, telephone: compte.telephone ?? '', point_de_vente: compte.point_de_vente ?? '', mot_de_passe: '' }
      : { ...VIDE, point_de_vente: pointsDeVente[0]?.id ?? '' })
  }

  async function enregistrer(e) {
    e.preventDefault()
    const corps = { ...formulaire, point_de_vente: formulaire.point_de_vente || null }
    if (formulaire.id && !corps.mot_de_passe) delete corps.mot_de_passe
    ;['id', 'role_libelle', 'point_de_vente_nom', 'totp_active', 'last_login', 'date_joined', 'is_active']
      .forEach((k) => delete corps[k])
    try {
      await api(formulaire.id ? `/utilisateurs/${formulaire.id}/` : '/utilisateurs/', {
        methode: formulaire.id ? 'PATCH' : 'POST', corps,
      })
      setMessage({ type: 'succes', texte: formulaire.id ? 'Compte modifié.' : 'Compte créé.' })
      setFormulaire(null)
      charger()
    } catch (err) {
      setErreurs(err.donnees)
    }
  }

  async function basculerActif(compte) {
    const verbe = compte.is_active ? 'désactiver' : 'réactiver'
    if (!window.confirm(`Voulez-vous ${verbe} le compte de ${compte.first_name} ${compte.last_name} ?`)) return
    try {
      await api(`/utilisateurs/${compte.id}/`, { methode: 'PATCH', corps: { is_active: !compte.is_active } })
      setMessage({ type: 'succes', texte: `Compte ${compte.is_active ? 'désactivé' : 'réactivé'}.` })
      charger()
    } catch (err) {
      setMessage({ type: 'erreur', texte: err.message })
    }
  }

  async function reinitialiser2fa(compte) {
    if (!window.confirm(`Réinitialiser la double authentification de ${compte.username} ?`)) return
    try {
      await api(`/utilisateurs/${compte.id}/reinitialiser-2fa/`, { methode: 'POST' })
      setMessage({ type: 'succes', texte: 'Il devra scanner un nouveau QR code à sa prochaine connexion.' })
      charger()
    } catch (err) {
      setMessage({ type: 'erreur', texte: err.message })
    }
  }

  const maj = (champ) => (e) => setFormulaire({ ...formulaire, [champ]: e.target.value })

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Employés</h1>
        {estAdmin && !formulaire && <Bouton onClick={() => ouvrir(null)}>+ Nouveau compte</Bouton>}
      </div>
      <Message type={message.type}>{message.texte}</Message>

      {formulaire && (
        <Carte titre={formulaire.id ? `Modifier ${formulaire.username}` : 'Nouveau compte'}>
          <form onSubmit={enregistrer} className="grid gap-4 sm:grid-cols-2">
            <Champ id="prenom" libelle="Prénom" required value={formulaire.first_name}
              onChange={maj('first_name')} erreur={premierMessage(erreurs.first_name)} />
            <Champ id="nom" libelle="Nom" required value={formulaire.last_name}
              onChange={maj('last_name')} erreur={premierMessage(erreurs.last_name)} />
            <Champ id="username" libelle="Identifiant de connexion" required autoCapitalize="none"
              value={formulaire.username} onChange={maj('username')} erreur={premierMessage(erreurs.username)} />
            <Champ id="tel" libelle="Téléphone (+221…)" inputMode="tel" placeholder="+221 77 123 45 67"
              value={formulaire.telephone} onChange={maj('telephone')} erreur={premierMessage(erreurs.telephone)} />
            <div>
              <label htmlFor="role" className="mb-1 block text-sm font-medium text-slate-700">Rôle</label>
              <select id="role" value={formulaire.role} onChange={maj('role')}
                className="block min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3">
                <option value="EMPLOYE">Employé (caissier)</option>
                <option value="GERANT">Gérant de point de vente</option>
                <option value="ADMIN">Administrateur</option>
              </select>
            </div>
            <div>
              <label htmlFor="pdv" className="mb-1 block text-sm font-medium text-slate-700">Point de vente</label>
              <select id="pdv" value={formulaire.point_de_vente} onChange={maj('point_de_vente')}
                className="block min-h-11 w-full rounded-xl border border-slate-300 bg-white px-3">
                <option value="">— Aucun (administrateur) —</option>
                {pointsDeVente.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
              </select>
              {erreurs.point_de_vente && <p className="mt-1 text-sm text-negatif">⚠ {premierMessage(erreurs.point_de_vente)}</p>}
            </div>
            <Champ id="mdp" type="password" autoComplete="new-password"
              libelle={formulaire.id ? 'Nouveau mot de passe (laisser vide pour ne pas changer)' : 'Mot de passe initial'}
              required={!formulaire.id} value={formulaire.mot_de_passe} onChange={maj('mot_de_passe')}
              erreur={premierMessage(erreurs.mot_de_passe)} />
            {(erreurs.detail || erreurs.non_field_errors || erreurs.role || erreurs.is_active) && (
              <div className="sm:col-span-2">
                <Message type="erreur">
                  {premierMessage(erreurs.detail || erreurs.non_field_errors || erreurs.role || erreurs.is_active)}
                </Message>
              </div>
            )}
            <div className="flex gap-2 sm:col-span-2">
              <Bouton type="submit">Enregistrer</Bouton>
              <Bouton type="button" variante="secondaire" onClick={() => setFormulaire(null)}>Annuler</Bouton>
            </div>
          </form>
        </Carte>
      )}

      <ul className="grid gap-3 sm:grid-cols-2">
        {comptes.map((c) => (
          <li key={c.id} className={`rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 ${c.is_active ? '' : 'opacity-60'}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="font-semibold">{c.first_name} {c.last_name}</p>
                <p className="text-sm text-slate-600">@{c.username} · {c.role_libelle}</p>
                <p className="text-sm text-slate-600">{c.point_de_vente_nom ?? 'Tous les points de vente'}</p>
                {c.telephone && <p className="text-sm text-slate-600">{formatTelephone(c.telephone)}</p>}
                <p className="text-xs text-slate-500">
                  Dernière connexion : {c.last_login ? formatDate(c.last_login) : 'jamais'}
                </p>
              </div>
              <span className={`shrink-0 rounded-full px-2 py-1 text-xs font-semibold ${c.is_active ? 'bg-green-50 text-positif' : 'bg-slate-100 text-slate-600'}`}>
                {c.is_active ? '● Actif' : '○ Désactivé'}
              </span>
            </div>
            {estAdmin && (
              <div className="mt-3 flex flex-wrap gap-2">
                <Bouton variante="secondaire" className="text-sm" onClick={() => ouvrir(c)}>Modifier</Bouton>
                {c.id !== moi.id && (
                  <Bouton variante={c.is_active ? 'danger' : 'secondaire'} className="text-sm" onClick={() => basculerActif(c)}>
                    {c.is_active ? 'Désactiver' : 'Réactiver'}
                  </Bouton>
                )}
                {c.role === 'ADMIN' && c.totp_active && (
                  <Bouton variante="secondaire" className="text-sm" onClick={() => reinitialiser2fa(c)}>Réinitialiser 2FA</Bouton>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
