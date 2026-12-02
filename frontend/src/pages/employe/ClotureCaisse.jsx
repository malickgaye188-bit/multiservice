// Fin de journée : l'employé compte son cash (et, s'il le peut, relève les
// soldes de ses services), puis ferme sa caisse. Le serveur calcule les écarts.
import { useState } from 'react'
import { TableauEcarts } from '../../composants/ecarts'
import { Bouton, ChampMontant, Message, Modale, PastilleService } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatMontant } from '../../lib/format'

export function FormulaireCloture({ services, onCloturee }) {
  const [ouvert, setOuvert] = useState(false)
  const [cash, setCash] = useState('')
  const [soldes, setSoldes] = useState({})
  const [commentaire, setCommentaire] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function cloturer(e) {
    e.preventDefault()
    if (cash === '') { setErreur('Saisissez le cash compté (0 si la caisse est vide).'); return }
    setEnvoi(true); setErreur('')
    try {
      const r = await api('/caisse/cloturer/', {
        methode: 'POST',
        corps: {
          cash_compte: cash,
          soldes: Object.entries(soldes).filter(([, m]) => m !== '').map(([service, montant]) => ({ service: Number(service), montant })),
          commentaire,
        },
      })
      setOuvert(false)
      onCloturee(r.ecarts)
    } catch (err) {
      setErreur(err.message)
    } finally {
      setEnvoi(false)
    }
  }

  if (!ouvert) return <Bouton variante="secondaire" className="w-full" onClick={() => setOuvert(true)}>Clôturer ma caisse</Bouton>

  return (
    <Modale titre="Clôturer ma caisse" onFermer={() => setOuvert(false)}>
      <form onSubmit={cloturer} className="space-y-4">
        <p className="text-sm text-slate-600">
          Comptez les billets et pièces. Ne regardez pas le montant théorique : saisissez ce que vous avez réellement.
        </p>
        <ChampMontant id="cash-compte" libelle="Cash compté" valeur={cash} onChange={setCash} autoFocus />
        <details className="rounded-xl bg-slate-50 p-3">
          <summary className="cursor-pointer text-sm font-medium">Soldes relevés sur les téléphones (facultatif)</summary>
          <div className="mt-3 space-y-3">
            {services.map((s) => (
              <ChampMontant key={s.id} id={`solde-${s.id}`} libelle={<PastilleService nom={s.nom} couleur={s.couleur} />}
                valeur={soldes[s.id] ?? ''} onChange={(v) => setSoldes({ ...soldes, [s.id]: v })} />
            ))}
          </div>
        </details>
        <div>
          <label htmlFor="commentaire-cloture" className="mb-1 block text-sm font-medium text-slate-700">Commentaire (facultatif)</label>
          <input id="commentaire-cloture" maxLength={255} value={commentaire} onChange={(e) => setCommentaire(e.target.value)}
            className="block min-h-11 w-full rounded-xl border border-slate-300 px-3 py-2" />
        </div>
        <Message type="erreur">{erreur}</Message>
        <div className="flex gap-2">
          <Bouton type="button" variante="secondaire" className="flex-1" onClick={() => setOuvert(false)}>Retour</Bouton>
          <Bouton type="submit" className="flex-1" disabled={envoi}>{envoi ? 'Clôture…' : 'Clôturer'}</Bouton>
        </div>
      </form>
    </Modale>
  )
}

export function ResultatCloture({ ecarts, onContinuer }) {
  const total = ecarts.reduce((s, l) => s + l.ecart, 0)
  const sansEcart = ecarts.every((l) => l.ecart === 0)
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <h2 className="text-lg font-semibold">Caisse clôturée</h2>
      <Message type={sansEcart ? 'succes' : 'erreur'}>
        {sansEcart
          ? 'Aucun écart : votre caisse est juste.'
          : `Écart constaté (${total < 0 ? 'manque' : 'excédent'} de ${formatMontant(Math.abs(total))}). L'administrateur a été prévenu.`}
      </Message>
      <TableauEcarts lignes={ecarts} />
      <Bouton className="w-full" onClick={onContinuer}>Terminé</Bouton>
    </section>
  )
}
