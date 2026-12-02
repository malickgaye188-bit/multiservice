// Contrôles : clôtures de caisse des employés (avec écarts) et clôtures de période.
import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../../auth/contexte'
import { Ecart, TableauEcarts } from '../../composants/ecarts'
import { Bouton, Carte, Message, Modale } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDate, formatDateHeure } from '../../lib/format'

function aujourdhui() {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Dakar' }).format(new Date())
}

function ClotureCaisses() {
  const [seulementEcarts, setSeulementEcarts] = useState(false)
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')
  const [controles, setControles] = useState(null)
  const [ouvert, setOuvert] = useState(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    const p = new URLSearchParams()
    if (seulementEcarts) p.set('ecart', '1')
    if (du) p.set('du', du)
    if (au) p.set('au', au)
    let actif = true
    api(`/controles/?${p}`)
      .then((c) => { if (actif) { setControles(c); setErreur('') } })
      .catch((e) => { if (actif) setErreur(e.message) })
    return () => { actif = false }
  }, [seulementEcarts, du, au])

  return (
    <Carte titre="Clôtures de caisse des employés">
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <label className="inline-flex items-center gap-2">
          <input type="checkbox" checked={seulementEcarts} onChange={(e) => setSeulementEcarts(e.target.checked)} className="size-4" />
          Seulement les caisses avec un écart
        </label>
        <label>Du <input type="date" value={du} onChange={(e) => setDu(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1" /></label>
        <label>Au <input type="date" value={au} onChange={(e) => setAu(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1" /></label>
      </div>
      <Message type="erreur">{erreur}</Message>
      {controles === null ? <p className="text-sm text-slate-500">Chargement…</p> : controles.length === 0 ? (
        <p className="text-sm text-slate-500">Aucune caisse clôturée pour ces critères.</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {controles.map((c) => (
            <li key={c.session}>
              <button onClick={() => setOuvert(c)} className="flex w-full items-center justify-between gap-2 py-3 text-left text-sm hover:bg-slate-50">
                <span className="min-w-0">
                  <span className="font-semibold">{c.employe_nom}</span>
                  <span className="block text-slate-500">Clôturée le {formatDateHeure(c.fermee_le)} · {c.point_de_vente_nom}</span>
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  <Ecart valeur={c.ecart_total} />
                  {c.nb_ecarts > 0 && <span className="block text-xs text-slate-500">{c.nb_ecarts} compte(s) en écart</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {ouvert && (
        <Modale titre={`Caisse de ${ouvert.employe_nom}`} onFermer={() => setOuvert(null)}>
          <p className="mb-3 text-sm text-slate-600">
            Ouverte le {formatDateHeure(ouvert.ouverte_le)}, clôturée le {formatDateHeure(ouvert.fermee_le)}.
            Théorique recalculé à partir des opérations validées.
          </p>
          <TableauEcarts lignes={ouvert.lignes} />
          {ouvert.lignes.some((l) => l.commentaire) && (
            <p className="mt-3 text-sm">Commentaire : {ouvert.lignes.find((l) => l.commentaire).commentaire}</p>
          )}
          <Bouton variante="secondaire" className="mt-4 w-full" onClick={() => setOuvert(null)}>Fermer</Bouton>
        </Modale>
      )}
    </Carte>
  )
}

function CloturesPeriode({ estAdmin }) {
  const [clotures, setClotures] = useState([])
  const [pdvs, setPdvs] = useState([])
  const [type, setType] = useState('JOUR')
  const [jour, setJour] = useState(aujourdhui())
  const [pdv, setPdv] = useState('')
  const [message, setMessage] = useState(['', ''])
  const [reouverture, setReouverture] = useState(null)
  const [motif, setMotif] = useState('')

  const charger = useCallback(async () => {
    try {
      setClotures(await api('/clotures/'))
    } catch (e) {
      setMessage(['erreur', e.message])
    }
  }, [])

  useEffect(() => {
    Promise.resolve().then(charger)
    if (estAdmin) api('/points-de-vente/').then((p) => { setPdvs(p); if (p[0]) setPdv(String(p[0].id)) }).catch(() => {})
  }, [charger, estAdmin])

  async function cloturer(e) {
    e.preventDefault()
    try {
      const c = await api('/clotures/', { methode: 'POST', corps: { type, jour, point_de_vente: Number(pdv) } })
      setMessage(['succes', `${c.type_libelle} du ${formatDate(c.date_debut)} au ${formatDate(c.date_fin)} clôturé(e). Plus aucune opération ne peut y être ajoutée ou annulée.`])
      charger()
    } catch (err) {
      setMessage(['erreur', err.message])
    }
  }

  async function rouvrir(e) {
    e.preventDefault()
    try {
      await api(`/clotures/${reouverture.id}/rouvrir/`, { methode: 'POST', corps: { motif } })
      setReouverture(null); setMotif('')
      setMessage(['succes', 'Période rouverte. La réouverture est inscrite au journal d’audit.'])
      charger()
    } catch (err) {
      setMessage(['erreur', err.message])
    }
  }

  return (
    <Carte titre="Clôtures de période">
      <p className="mb-3 text-sm text-slate-600">
        Clôturer une période la verrouille : plus de saisie ni d&apos;annulation à ces dates. Les chiffres ne sont pas figés
        en base, ils restent recalculés ; c&apos;est le registre qui ne bouge plus.
      </p>
      {estAdmin && (
        <form onSubmit={cloturer} className="mb-4 flex flex-wrap items-end gap-3 text-sm">
          <label>Période
            <select value={type} onChange={(e) => setType(e.target.value)} className="mt-1 block min-h-11 rounded-xl border border-slate-300 px-3">
              <option value="JOUR">Journée</option><option value="MOIS">Mois</option><option value="ANNEE">Année</option>
            </select>
          </label>
          <label>{type === 'JOUR' ? 'Jour' : 'Un jour de la période'}
            <input type="date" value={jour} onChange={(e) => setJour(e.target.value)} className="mt-1 block min-h-11 rounded-xl border border-slate-300 px-3" />
          </label>
          {pdvs.length > 1 && (
            <label>Point de vente
              <select value={pdv} onChange={(e) => setPdv(e.target.value)} className="mt-1 block min-h-11 rounded-xl border border-slate-300 px-3">
                {pdvs.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
              </select>
            </label>
          )}
          <Bouton type="submit">Clôturer</Bouton>
        </form>
      )}
      <div className="mb-3"><Message type={message[0] || 'info'}>{message[1]}</Message></div>
      {clotures.length === 0 ? <p className="text-sm text-slate-500">Aucune période clôturée.</p> : (
        <ul className="divide-y divide-slate-100">
          {clotures.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
              <span>
                <span className="font-semibold">{c.type_libelle}</span> du {formatDate(c.date_debut)} au {formatDate(c.date_fin)}
                <span className="block text-slate-500">
                  {c.point_de_vente_nom} · clôturée par {c.cloturee_par_nom} le {formatDateHeure(c.cloturee_le)}
                  {c.statut === 'ROUVERTE' && ` · rouverte par ${c.rouverte_par_nom} : « ${c.motif_reouverture} »`}
                </span>
              </span>
              {c.statut === 'CLOTUREE' ? (
                <span className="flex items-center gap-2">
                  <span className="rounded-full bg-slate-100 px-2 py-1 text-xs font-semibold">🔒 Clôturée</span>
                  {estAdmin && <Bouton variante="danger" className="min-h-9 py-1 text-sm" onClick={() => setReouverture(c)}>Rouvrir</Bouton>}
                </span>
              ) : <span className="rounded-full bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-800">↺ Rouverte</span>}
            </li>
          ))}
        </ul>
      )}
      {reouverture && (
        <Modale titre="Rouvrir la période" onFermer={() => setReouverture(null)}>
          <form onSubmit={rouvrir} className="space-y-3">
            <p className="text-sm text-slate-600">
              {reouverture.type_libelle} du {formatDate(reouverture.date_debut)} au {formatDate(reouverture.date_fin)}.
              Le motif est obligatoire et sera conservé.
            </p>
            <label htmlFor="motif-reouverture" className="block text-sm font-medium">Motif</label>
            <textarea id="motif-reouverture" value={motif} onChange={(e) => setMotif(e.target.value)} required minLength={5}
              className="block w-full rounded-xl border border-slate-300 px-3 py-2" rows={3} />
            <div className="flex gap-2">
              <Bouton type="button" variante="secondaire" className="flex-1" onClick={() => setReouverture(null)}>Retour</Bouton>
              <Bouton type="submit" variante="danger" className="flex-1">Rouvrir</Bouton>
            </div>
          </form>
        </Modale>
      )}
    </Carte>
  )
}

export default function Controles() {
  const { utilisateur } = useAuth()
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Contrôles et clôtures</h1>
      <ClotureCaisses />
      <CloturesPeriode estAdmin={utilisateur.role === 'ADMIN'} />
    </div>
  )
}
