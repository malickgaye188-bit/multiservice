// Administration des crédits : total dû, prêts en retard, fiches clients, annulations motivées.
import { useCallback, useEffect, useState } from 'react'
import { CartePret } from '../../composants/credits'
import { Bouton, Champ, Message, Modale } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatMontant, formatTelephone } from '../../lib/format'

function DemandeMotif({ titre, onValider, onFermer }) {
  const [motif, setMotif] = useState('')
  const [erreur, setErreur] = useState('')
  return (
    <Modale titre={titre} onFermer={onFermer}>
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault()
        try { await onValider(motif) } catch (err) { setErreur(err.message) }
      }}>
        <label htmlFor="motif-credit" className="block text-sm font-medium">Motif (obligatoire)</label>
        <textarea id="motif-credit" required minLength={5} maxLength={500} rows={2} value={motif}
          onChange={(e) => setMotif(e.target.value)} className="block w-full rounded-xl border border-slate-300 p-2" />
        <Message type="erreur">{erreur}</Message>
        <div className="flex gap-2">
          <Bouton type="submit" variante="danger">Confirmer l&apos;annulation</Bouton>
          <Bouton type="button" variante="secondaire" onClick={onFermer}>Retour</Bouton>
        </div>
      </form>
    </Modale>
  )
}

export default function Clients() {
  const [total, setTotal] = useState(null)
  const [clients, setClients] = useState([])
  const [recherche, setRecherche] = useState('')
  const [debiteurs, setDebiteurs] = useState(true)
  const [fiche, setFiche] = useState(null)
  const [annulation, setAnnulation] = useState(null) // { titre, url }
  const [message, setMessage] = useState({ type: 'info', texte: '' })

  const charger = useCallback(async () => {
    const p = new URLSearchParams()
    if (recherche.trim()) p.set('recherche', recherche.trim())
    if (debiteurs) p.set('debiteurs', '1')
    try {
      const [t, c] = await Promise.all([api('/credits/total-du/'), api(`/clients/?${p}`)])
      setTotal(t); setClients(c)
    } catch (e) {
      setMessage({ type: 'erreur', texte: e.message })
    }
  }, [recherche, debiteurs])
  useEffect(() => { Promise.resolve().then(charger) }, [charger])

  const ouvrirFiche = async (id) => setFiche(await api(`/clients/${id}/`))

  async function annuler(motif) {
    await api(annulation.url, { methode: 'POST', corps: { motif } })
    setAnnulation(null)
    setMessage({ type: 'succes', texte: 'Annulation enregistrée. Elle reste visible dans l\'historique.' })
    await ouvrirFiche(fiche.id)
    charger()
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Clients et prêts</h1>
      {total && (
        <div className="grid gap-3 sm:grid-cols-2">
          <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <p className="text-sm text-slate-600">Total dû par les clients</p>
            <p className="text-3xl font-bold tabular-nums">{formatMontant(total.total_du)}</p>
          </section>
          <section className={`rounded-2xl p-4 shadow-sm ring-1 ${total.prets_en_retard ? 'bg-red-50 ring-red-200' : 'bg-white ring-slate-200'}`}>
            <p className="text-sm text-slate-600">Prêts en retard</p>
            <p className={`text-3xl font-bold tabular-nums ${total.prets_en_retard ? 'text-negatif' : ''}`}>
              {total.prets_en_retard ? '⚠ ' : ''}{total.prets_en_retard} · {formatMontant(total.montant_en_retard)}
            </p>
          </section>
        </div>
      )}
      <Message type={message.type}>{message.texte}</Message>

      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1">
          <Champ id="rech-client" libelle="Rechercher (nom, téléphone)" type="search" value={recherche}
            onChange={(e) => setRecherche(e.target.value)} />
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-5" checked={debiteurs} onChange={(e) => setDebiteurs(e.target.checked)} />
          Seulement les clients qui doivent de l&apos;argent
        </label>
      </div>

      <ul className="divide-y divide-slate-100 rounded-2xl bg-white shadow-sm ring-1 ring-slate-200">
        {clients.length === 0 && <li className="p-4 text-sm text-slate-500">Aucun client.</li>}
        {clients.map((c) => (
          <li key={c.id}>
            <button onClick={() => ouvrirFiche(c.id)} className="flex w-full items-center justify-between gap-3 p-4 text-left hover:bg-slate-50">
              <span>
                <span className="block font-semibold">{c.nom}</span>
                {c.telephone && <span className="text-sm text-slate-600">{formatTelephone(c.telephone)}</span>}
              </span>
              <span className={`font-bold tabular-nums ${c.reste_du > 0 ? 'text-negatif' : 'text-slate-500'}`}>
                {c.reste_du > 0 ? `Doit ${formatMontant(c.reste_du)}` : 'Rien à payer'}
              </span>
            </button>
          </li>
        ))}
      </ul>

      {fiche && !annulation && (
        <Modale titre={`Fiche client · ${fiche.nom}`} onFermer={() => setFiche(null)}>
          <p className="mb-3 text-sm">
            {fiche.telephone && <>{formatTelephone(fiche.telephone)} · </>}
            Reste dû : <strong className={fiche.reste_du > 0 ? 'text-negatif' : ''}>{formatMontant(fiche.reste_du)}</strong>
          </p>
          <div className="space-y-3">
            {fiche.prets.length === 0 && <p className="text-sm text-slate-500">Aucun prêt.</p>}
            {fiche.prets.map((p) => (
              <CartePret key={p.id} pret={p}
                actions={p.statut !== 'ANNULE' && p.remboursements.every((r) => r.statut === 'ANNULEE') && (
                  <Bouton variante="danger" className="text-sm"
                    onClick={() => setAnnulation({ titre: `Annuler le prêt n° ${p.id}`, url: `/prets/${p.id}/annuler/` })}>
                    Annuler le prêt
                  </Bouton>
                )}
                actionsRemboursement={(r) => (
                  <button className="text-xs text-negatif underline"
                    onClick={() => setAnnulation({ titre: `Annuler le remboursement de ${formatMontant(r.montant)}`, url: `/remboursements/${r.id}/annuler/` })}>
                    Annuler
                  </button>
                )} />
            ))}
          </div>
          <Bouton variante="secondaire" className="mt-3 w-full" onClick={() => setFiche(null)}>Fermer</Bouton>
        </Modale>
      )}
      {annulation && <DemandeMotif titre={annulation.titre} onValider={annuler} onFermer={() => setAnnulation(null)} />}
    </div>
  )
}
