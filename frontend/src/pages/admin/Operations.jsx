// Suivi de toutes les transactions : filtres, recherche, détail et annulation motivée.
import { useCallback, useEffect, useState } from 'react'
import { Bouton, Carte, Message, Modale, PastilleService } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDateHeure, formatMontant, formatSigne, formatTelephone } from '../../lib/format'

const aujourdhui = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Dakar' }).format(new Date())
const FILTRES_DEPART = { du: aujourdhui(), au: aujourdhui(), employe: '', service: '', type: '', statut: '', recherche: '' }
const TYPES = [
  ['DEPOT', 'Dépôt'], ['RETRAIT', 'Retrait'], ['APPRO', 'Approvisionnement'], ['RAPATRIEMENT', 'Rapatriement'],
  ['PRET', 'Prêt'], ['REMBOURSEMENT', 'Remboursement'],
]

function Selecteur({ id, libelle, valeur, onChange, options }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-slate-600">{libelle}</label>
      <select id={id} value={valeur} onChange={(e) => onChange(e.target.value)}
        className="block min-h-11 w-full rounded-xl border border-slate-300 bg-white px-2 text-sm">
        <option value="">Tous</option>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  )
}

export default function Operations() {
  const [filtres, setFiltres] = useState(FILTRES_DEPART)
  const [resultat, setResultat] = useState({ count: 0, results: [] })
  const [page, setPage] = useState(1)
  const [employes, setEmployes] = useState([])
  const [services, setServices] = useState([])
  const [detail, setDetail] = useState(null)
  const [motif, setMotif] = useState('')
  const [message, setMessage] = useState({ type: 'info', texte: '' })

  const charger = useCallback(async () => {
    const parametres = new URLSearchParams(Object.entries({ ...filtres, page }).filter(([, v]) => v !== ''))
    try {
      setResultat(await api(`/operations/?${parametres}`))
    } catch (e) {
      setMessage({ type: 'erreur', texte: e.message })
    }
  }, [filtres, page])

  useEffect(() => { Promise.resolve().then(charger) }, [charger])
  useEffect(() => {
    Promise.all([api('/utilisateurs/'), api('/services/')]).then(([u, s]) => { setEmployes(u); setServices(s) })
  }, [])

  const maj = (champ) => (valeur) => { setPage(1); setFiltres((f) => ({ ...f, [champ]: valeur })) }

  async function annuler(e) {
    e.preventDefault()
    try {
      const op = await api(`/operations/${detail.id}/annuler/`, { methode: 'POST', corps: { motif } })
      setDetail(op)
      setMotif('')
      setMessage({ type: 'succes', texte: `Opération n° ${op.id} annulée. Elle reste visible mais sort des calculs.` })
      charger()
    } catch (err) {
      setMessage({ type: 'erreur', texte: err.message })
    }
  }

  const pages = Math.max(1, Math.ceil(resultat.count / 50))

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Transactions</h1>
      <Carte>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div>
            <label htmlFor="du" className="mb-1 block text-xs font-medium text-slate-600">Du</label>
            <input id="du" type="date" value={filtres.du} onChange={(e) => maj('du')(e.target.value)}
              className="block min-h-11 w-full rounded-xl border border-slate-300 px-2 text-sm" />
          </div>
          <div>
            <label htmlFor="au" className="mb-1 block text-xs font-medium text-slate-600">Au</label>
            <input id="au" type="date" value={filtres.au} onChange={(e) => maj('au')(e.target.value)}
              className="block min-h-11 w-full rounded-xl border border-slate-300 px-2 text-sm" />
          </div>
          <Selecteur id="f-employe" libelle="Employé" valeur={filtres.employe} onChange={maj('employe')}
            options={employes.map((u) => [u.id, `${u.first_name} ${u.last_name}`])} />
          <Selecteur id="f-service" libelle="Service" valeur={filtres.service} onChange={maj('service')}
            options={services.map((s) => [s.id, s.nom])} />
          <Selecteur id="f-type" libelle="Type" valeur={filtres.type} onChange={maj('type')} options={TYPES} />
          <Selecteur id="f-statut" libelle="Statut" valeur={filtres.statut} onChange={maj('statut')}
            options={[['VALIDEE', 'Validée'], ['ANNULEE', 'Annulée']]} />
          <div className="col-span-2">
            <label htmlFor="recherche" className="mb-1 block text-xs font-medium text-slate-600">Recherche (référence, téléphone, n°)</label>
            <input id="recherche" type="search" value={filtres.recherche} onChange={(e) => maj('recherche')(e.target.value)}
              className="block min-h-11 w-full rounded-xl border border-slate-300 px-3 text-sm" />
          </div>
        </div>
        <button className="mt-3 text-sm text-marque underline" onClick={() => { setPage(1); setFiltres({ ...FILTRES_DEPART, du: '', au: '' }) }}>
          Toutes les dates
        </button>
      </Carte>

      <Message type={message.type}>{message.texte}</Message>
      <p className="text-sm text-slate-600">{resultat.count} opération(s)</p>

      <ul className="space-y-2">
        {resultat.results.map((o) => (
          <li key={o.id}>
            <button onClick={() => { setDetail(o); setMotif('') }}
              className={`flex w-full items-center justify-between gap-3 rounded-xl bg-white p-3 text-left shadow-sm ring-1 ring-slate-200 hover:ring-marque ${o.statut === 'ANNULEE' ? 'opacity-60' : ''}`}>
              <span className="min-w-0 text-sm">
                <span className="block font-semibold">
                  <PastilleService nom={o.service_nom ? `${o.type_libelle} · ${o.service_nom}` : `${o.type_libelle} · Caisse`} couleur={o.service_couleur ?? '#64748b'} />
                </span>
                <span className="block text-slate-600">n° {o.id} · {formatDateHeure(o.date_operation)} · {o.employe_nom}</span>
                {o.statut === 'ANNULEE' && <span className="block font-semibold text-negatif">✖ Annulée</span>}
              </span>
              <span className={`shrink-0 text-right font-semibold tabular-nums ${o.statut === 'ANNULEE' ? 'line-through' : ''}`}>
                {formatMontant(o.montant)}
                {o.commission > 0 && <span className="block text-xs font-normal text-positif">+ {formatMontant(o.commission)}</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>

      {pages > 1 && (
        <div className="flex items-center justify-center gap-3">
          <Bouton variante="secondaire" disabled={page === 1} onClick={() => setPage(page - 1)}>← Précédent</Bouton>
          <span className="text-sm">Page {page} / {pages}</span>
          <Bouton variante="secondaire" disabled={page === pages} onClick={() => setPage(page + 1)}>Suivant →</Bouton>
        </div>
      )}

      {detail && (
        <Modale titre={`Opération n° ${detail.id}`} onFermer={() => setDetail(null)}>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
            <dt className="text-slate-500">Type</dt><dd>{detail.type_libelle}</dd>
            <dt className="text-slate-500">Service</dt><dd>{detail.service_nom ? <PastilleService nom={detail.service_nom} couleur={detail.service_couleur} /> : 'Caisse (cash)'}</dd>
            <dt className="text-slate-500">Montant</dt><dd className="font-semibold">{formatMontant(detail.montant)}</dd>
            <dt className="text-slate-500">Commission</dt><dd>{formatMontant(detail.commission)}</dd>
            <dt className="text-slate-500">Effet caisse</dt><dd>{formatSigne(detail.effet_caisse)}</dd>
            <dt className="text-slate-500">Effet service</dt><dd>{formatSigne(detail.effet_service)}</dd>
            <dt className="text-slate-500">Référence</dt><dd>{detail.reference || '—'}</dd>
            <dt className="text-slate-500">Client</dt><dd>{formatTelephone(detail.telephone_client) || '—'}</dd>
            <dt className="text-slate-500">Saisie par</dt><dd>{detail.employe_nom}</dd>
            <dt className="text-slate-500">Date</dt><dd>{formatDateHeure(detail.date_operation)}</dd>
            <dt className="text-slate-500">Point de vente</dt><dd>{detail.point_de_vente_nom}</dd>
            <dt className="text-slate-500">Statut</dt>
            <dd className={detail.statut === 'ANNULEE' ? 'font-semibold text-negatif' : 'text-positif'}>
              {detail.statut === 'ANNULEE' ? '✖' : '✔'} {detail.statut_libelle}
            </dd>
          </dl>
          {detail.statut === 'ANNULEE' ? (
            <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm">
              Annulée par {detail.annulee_par_nom} le {formatDateHeure(detail.annulee_le)}.<br />
              Motif : {detail.motif_annulation}
            </p>
          ) : ['PRET', 'REMBOURSEMENT'].includes(detail.type) ? (
            <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm">
              Les prêts et remboursements s&apos;annulent depuis la fiche du client (menu « Clients et prêts »).
            </p>
          ) : (
            <form onSubmit={annuler} className="mt-4 space-y-2">
              <label htmlFor="motif" className="block text-sm font-medium">Motif d&apos;annulation (obligatoire)</label>
              <textarea id="motif" required minLength={5} maxLength={500} value={motif}
                onChange={(e) => setMotif(e.target.value)} rows={2}
                className="block w-full rounded-xl border border-slate-300 p-2" />
              <Bouton type="submit" variante="danger">Annuler cette opération</Bouton>
            </form>
          )}
          <Bouton variante="secondaire" className="mt-3 w-full" onClick={() => setDetail(null)}>Fermer</Bouton>
        </Modale>
      )}
    </div>
  )
}
