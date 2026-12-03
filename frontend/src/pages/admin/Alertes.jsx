// Alertes : à traiter / traitées. Traiter une alerte = « je l'ai vue et j'ai agi » (inscrit au journal d'audit).
import { useCallback, useState } from 'react'
import { useAuth } from '../../auth/contexte'
import { BadgeNiveau, LienAlerte } from '../../composants/alertes'
import { Bouton, Carte, Message, Modale } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDateHeure } from '../../lib/format'
import { useRafraichissement } from '../../lib/useRafraichissement'

const TYPES = [
  ['', 'Tous les types'],
  ['ECART_CAISSE', 'Écart de caisse'],
  ['SOLDE_BAS', 'Solde bas'],
  ['MONTANT_INHABITUEL', 'Montant inhabituel'],
  ['ANNULATIONS_REPETEES', 'Annulations répétées'],
  ['PRET_EN_RETARD', 'Prêt en retard'],
]

export default function Alertes() {
  const { utilisateur } = useAuth()
  const estAdmin = utilisateur.role === 'ADMIN'
  const [statut, setStatut] = useState('a_traiter')
  const [type, setType] = useState('')
  const [page, setPage] = useState(null)
  const [enTraitement, setEnTraitement] = useState(null)
  const [commentaire, setCommentaire] = useState('')
  const [message, setMessage] = useState(['', ''])

  const charger = useCallback(async () => {
    const p = new URLSearchParams({ statut, taille: '100' })
    if (type) p.set('type', type)
    setPage(await api(`/alertes/?${p}`))
  }, [statut, type])
  const { erreur, actualiser } = useRafraichissement(charger, 30)

  async function traiter(e) {
    e.preventDefault()
    try {
      await api(`/alertes/${enTraitement.id}/traiter/`, { methode: 'POST', corps: { commentaire } })
      setEnTraitement(null); setCommentaire('')
      setMessage(['succes', 'Alerte marquée comme traitée.'])
      actualiser()
      window.dispatchEvent(new Event('alertes-modifiees'))
    } catch (err) {
      setMessage(['erreur', err.message])
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Alertes</h1>
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex gap-1" role="group" aria-label="Statut">
          {[['a_traiter', 'À traiter'], ['traitees', 'Traitées'], ['toutes', 'Toutes']].map(([c, l]) => (
            <button key={c} onClick={() => setStatut(c)} aria-pressed={statut === c}
              className={`rounded-lg px-3 py-2 text-sm font-medium ring-1 ${statut === c ? 'bg-marque text-white ring-marque' : 'bg-white ring-slate-300 hover:bg-slate-50'}`}>
              {l}
            </button>
          ))}
        </div>
        <select aria-label="Type d'alerte" value={type} onChange={(e) => setType(e.target.value)} className="min-h-10 rounded-lg border border-slate-300 px-2 text-sm">
          {TYPES.map(([c, l]) => <option key={c} value={c}>{l}</option>)}
        </select>
      </div>
      <Message type="erreur">{erreur}</Message>
      <Message type={message[0] || 'info'}>{message[1]}</Message>

      <Carte>
        {!page ? <p className="text-sm text-slate-500">Chargement…</p> : page.results.length === 0 ? (
          <p className="text-sm text-slate-500">{statut === 'a_traiter' ? '✔ Aucune alerte à traiter.' : 'Aucune alerte.'}</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {page.results.map((a) => (
              <li key={a.id} className="flex flex-wrap items-start gap-3 py-3 text-sm">
                <BadgeNiveau niveau={a.niveau} />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{a.message}</p>
                  <p className="text-slate-500">
                    {a.type_libelle} · {formatDateHeure(a.cree_le)} · {a.point_de_vente_nom}
                    {a.traitee && ` · traitée par ${a.traitee_par_nom} le ${formatDateHeure(a.traitee_le)}`}
                  </p>
                  <LienAlerte alerte={a} estAdmin={estAdmin} />
                </div>
                {!a.traitee && <Bouton variante="secondaire" className="min-h-9 py-1 text-sm" onClick={() => setEnTraitement(a)}>Marquer traitée</Bouton>}
              </li>
            ))}
          </ul>
        )}
        {page && page.count > page.results.length && (
          <p className="mt-3 text-xs text-slate-500">{page.results.length} affichées sur {page.count}.</p>
        )}
      </Carte>

      {enTraitement && (
        <Modale titre="Marquer l'alerte comme traitée" onFermer={() => setEnTraitement(null)}>
          <form onSubmit={traiter} className="space-y-3">
            <p className="text-sm">{enTraitement.message}</p>
            <label htmlFor="commentaire-alerte" className="block text-sm font-medium">Ce qui a été fait (facultatif)</label>
            <input id="commentaire-alerte" maxLength={255} value={commentaire} onChange={(e) => setCommentaire(e.target.value)}
              className="block min-h-11 w-full rounded-xl border border-slate-300 px-3" placeholder="Ex. : vu avec l'employé, argent retrouvé" />
            <div className="flex gap-2">
              <Bouton type="button" variante="secondaire" className="flex-1" onClick={() => setEnTraitement(null)}>Retour</Bouton>
              <Bouton type="submit" className="flex-1">Confirmer</Bouton>
            </div>
          </form>
        </Modale>
      )}
    </div>
  )
}
