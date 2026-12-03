// Journal d'audit (administrateur, lecture seule) : qui a fait quoi, quand, avant / après.
import { useEffect, useMemo, useState } from 'react'
import { Bouton, Carte, Message, Modale } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDateHeure } from '../../lib/format'

/** Affiche un objet JSON sous forme de liste « clé : valeur » lisible. */
function Valeurs({ titre, valeurs, autres }) {
  if (!valeurs) return null
  return (
    <div>
      <h3 className="mb-1 text-sm font-semibold">{titre}</h3>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 rounded-xl bg-slate-50 p-3 text-xs">
        {Object.entries(valeurs).map(([cle, v]) => {
          const change = autres && JSON.stringify(autres[cle]) !== JSON.stringify(v)
          return (
            <div key={cle} className="contents">
              <dt className="text-slate-500">{cle}</dt>
              <dd className={`break-all ${change ? 'font-semibold' : ''}`}>
                {typeof v === 'object' && v !== null ? JSON.stringify(v) : String(v ?? '—')}
                {change && <span className="ml-1 text-slate-500">(modifié)</span>}
              </dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}

export default function Journal() {
  const [filtres, setFiltres] = useState({ actions: [], objets: [] })
  const [utilisateurs, setUtilisateurs] = useState([])
  const [f, setF] = useState({ utilisateur: '', action: '', objet_type: '', du: '', au: '' })
  const [numero, setNumero] = useState(1)
  const [page, setPage] = useState(null)
  const [detail, setDetail] = useState(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    api('/journal/filtres/').then(setFiltres).catch(() => {})
    api('/utilisateurs/').then(setUtilisateurs).catch(() => {})
  }, [])

  const requete = useMemo(() => {
    const p = new URLSearchParams({ page: String(numero) })
    for (const [k, v] of Object.entries(f)) if (v) p.set(k, v)
    return p.toString()
  }, [f, numero])

  useEffect(() => {
    let actif = true
    api(`/journal/?${requete}`)
      .then((d) => { if (actif) { setPage(d); setErreur('') } })
      .catch((e) => { if (actif) setErreur(e.message) })
    return () => { actif = false }
  }, [requete])

  const changer = (cle) => (e) => { setF({ ...f, [cle]: e.target.value }); setNumero(1) }
  const select = 'min-h-10 rounded-lg border border-slate-300 px-2 text-sm'
  const nbPages = page ? Math.max(1, Math.ceil(page.count / 50)) : 1

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Journal d&apos;audit</h1>
      <p className="text-sm text-slate-600">
        Chaque action sensible est inscrite ici. Ce journal ne peut être ni modifié ni effacé, même directement dans la base.
      </p>
      <div className="flex flex-wrap gap-2">
        <select aria-label="Utilisateur" value={f.utilisateur} onChange={changer('utilisateur')} className={select}>
          <option value="">Tous les utilisateurs</option>
          {utilisateurs.map((u) => (
            <option key={u.id} value={u.id}>{`${u.first_name} ${u.last_name}`.trim() || u.username}</option>
          ))}
        </select>
        <select aria-label="Action" value={f.action} onChange={changer('action')} className={select}>
          <option value="">Toutes les actions</option>
          {filtres.actions.map((a) => <option key={a.code} value={a.code}>{a.libelle}</option>)}
        </select>
        <select aria-label="Objet" value={f.objet_type} onChange={changer('objet_type')} className={select}>
          <option value="">Tous les objets</option>
          {filtres.objets.map((o) => <option key={o} value={o}>{o}</option>)}
        </select>
        <label className="text-sm">Du <input type="date" value={f.du} onChange={changer('du')} className="ml-1 rounded-lg border border-slate-300 px-2 py-1" /></label>
        <label className="text-sm">Au <input type="date" value={f.au} onChange={changer('au')} className="ml-1 rounded-lg border border-slate-300 px-2 py-1" /></label>
      </div>
      <Message type="erreur">{erreur}</Message>

      <Carte>
        {!page ? <p className="text-sm text-slate-500">Chargement…</p> : page.results.length === 0 ? (
          <p className="text-sm text-slate-500">Aucune entrée pour ces critères.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-slate-500">
                <th className="py-1 pr-3 font-medium">Date</th>
                <th className="py-1 pr-3 font-medium">Utilisateur</th>
                <th className="py-1 pr-3 font-medium">Action</th>
                <th className="py-1 pr-3 font-medium">Objet</th>
                <th className="py-1 font-medium">Adresse IP</th>
              </tr></thead>
              <tbody>
                {page.results.map((l) => (
                  <tr key={l.id} className="cursor-pointer border-t border-slate-100 hover:bg-slate-50" onClick={() => setDetail(l)}>
                    <td className="whitespace-nowrap py-2 pr-3 tabular-nums">{formatDateHeure(l.cree_le)}</td>
                    <td className="py-2 pr-3">{l.utilisateur_nom}</td>
                    <td className="py-2 pr-3">
                      <button className="text-left font-medium text-marque underline" onClick={(e) => { e.stopPropagation(); setDetail(l) }}>
                        {l.action_libelle}
                      </button>
                    </td>
                    <td className="py-2 pr-3 text-slate-600">{l.objet_type}{l.objet_id && ` n° ${l.objet_id}`}</td>
                    <td className="py-2 text-slate-500">{l.adresse_ip ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {page && page.count > 0 && (
          <div className="mt-3 flex items-center justify-between text-sm">
            <span className="text-slate-500">{page.count} entrée(s) · page {numero} sur {nbPages}</span>
            <span className="flex gap-2">
              <Bouton variante="secondaire" className="min-h-9 py-1" disabled={!page.previous} onClick={() => setNumero(numero - 1)}>Précédente</Bouton>
              <Bouton variante="secondaire" className="min-h-9 py-1" disabled={!page.next} onClick={() => setNumero(numero + 1)}>Suivante</Bouton>
            </span>
          </div>
        )}
      </Carte>

      {detail && (
        <Modale titre={`${detail.action_libelle} · ${detail.objet_type}${detail.objet_id ? ` n° ${detail.objet_id}` : ''}`} onFermer={() => setDetail(null)}>
          <p className="mb-3 text-sm text-slate-600">
            Par {detail.utilisateur_nom}, le {formatDateHeure(detail.cree_le)}{detail.adresse_ip && ` depuis ${detail.adresse_ip}`}.
          </p>
          <div className="space-y-3">
            <Valeurs titre="Avant" valeurs={detail.ancienne_valeur} autres={detail.nouvelle_valeur} />
            <Valeurs titre="Après" valeurs={detail.nouvelle_valeur} autres={detail.ancienne_valeur} />
            {!detail.ancienne_valeur && !detail.nouvelle_valeur && <p className="text-sm text-slate-500">Pas de détail enregistré.</p>}
          </div>
          <Bouton variante="secondaire" className="mt-4 w-full" onClick={() => setDetail(null)}>Fermer</Bouton>
        </Modale>
      )}
    </div>
  )
}
