// Bilans automatiques (administrateur ; le gérant voit son point de vente).
// Rien n'est saisi ici : chaque chiffre est recalculé par le serveur à partir
// des opérations validées, à chaque affichage.
import { useEffect, useMemo, useState } from 'react'
import { useAuth } from '../../auth/contexte'
import { Ecart } from '../../composants/ecarts'
import GraphiqueColonnes from '../../composants/GraphiqueColonnes'
import { Carte, Message, PastilleService } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDate, formatDateHeure, formatMontant, formatSigne } from '../../lib/format'

const PERIODES = [
  ['aujourdhui', "Aujourd'hui"],
  ['depuis_lundi', 'Depuis lundi'],
  ['depuis_jeudi', 'Depuis jeudi'],
  ['semaine', '7 derniers jours'],
  ['mois', 'Ce mois'],
  ['annee', 'Cette année'],
  ['libre', 'Dates au choix'],
]
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']

/** Série du graphique : par jour, ou par mois si la période dépasse ~2 mois (sinon les colonnes deviennent illisibles). */
function serieBenefice(parJour) {
  if (parJour.length <= 62) {
    return {
      unite: 'jour',
      etiquettes: parJour.map((j) => `${j.jour.slice(8, 10)}/${j.jour.slice(5, 7)}`),
      valeurs: parJour.map((j) => j.commissions),
    }
  }
  const mois = new Map()
  for (const j of parJour) {
    const cle = j.jour.slice(0, 7)
    mois.set(cle, (mois.get(cle) ?? 0) + j.commissions)
  }
  return {
    unite: 'mois',
    etiquettes: [...mois.keys()].map((c) => `${MOIS[Number(c.slice(5, 7)) - 1]} ${c.slice(0, 4)}`),
    valeurs: [...mois.values()],
  }
}

function Variation({ valeur, ecart }) {
  if (valeur === null) return <span className="text-slate-500">pas de base de comparaison</span>
  const hausse = ecart >= 0
  return (
    <span className={hausse ? 'text-positif' : 'text-negatif'}>
      <span aria-hidden="true">{hausse ? '▲' : '▼'} </span>
      {formatSigne(ecart)} ({valeur > 0 ? '+' : ''}{valeur.toLocaleString('fr-FR')} %)
    </span>
  )
}

function Tuile({ libelle, valeur, detail }) {
  return (
    <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <p className="text-sm text-slate-600">{libelle}</p>
      <p className="text-xl font-bold tabular-nums">{valeur}</p>
      {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
    </div>
  )
}

/** Part du bénéfice par service : barres horizontales classées, une seule teinte (la longueur porte l'information). */
function PartsBenefice({ services }) {
  const max = Math.max(...services.map((s) => s.commissions), 1)
  return (
    <ul className="space-y-3">
      {services.map((s) => (
        <li key={s.service}>
          <div className="flex items-baseline justify-between gap-2 text-sm">
            <PastilleService nom={s.nom} couleur={s.couleur} />
            <span className="tabular-nums">
              <span className="font-semibold">{formatMontant(s.commissions)}</span>
              <span className="text-slate-500"> · {s.part_benefice.toLocaleString('fr-FR')} %</span>
            </span>
          </div>
          <div className="mt-1 h-2 rounded-full bg-slate-100" aria-hidden="true">
            <div className="h-2 rounded-full bg-marque" style={{ width: `${(100 * s.commissions) / max}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}

export default function Bilans() {
  const { utilisateur } = useAuth()
  const estAdmin = utilisateur.role === 'ADMIN'
  const [code, setCode] = useState('aujourdhui')
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')
  const [pdv, setPdv] = useState('')
  const [pdvs, setPdvs] = useState([])
  const [bilan, setBilan] = useState(null)
  const [erreur, setErreur] = useState('')

  const parametres = useMemo(() => {
    const p = new URLSearchParams({ periode: code })
    if (code === 'libre') { p.set('du', du); p.set('au', au) }
    if (pdv) p.set('point_de_vente', pdv)
    return p.toString()
  }, [code, du, au, pdv])
  const pret = code !== 'libre' || (du && au)

  useEffect(() => {
    if (estAdmin) api('/points-de-vente/').then(setPdvs).catch(() => {})
  }, [estAdmin])

  useEffect(() => {
    if (!pret) return
    let actif = true
    api(`/bilans/?${parametres}`)
      .then((b) => { if (actif) { setBilan(b); setErreur('') } })
      .catch((e) => { if (actif) setErreur(e.message) })
    return () => { actif = false }
  }, [parametres, pret])

  const serie = useMemo(() => (bilan ? serieBenefice(bilan.par_jour) : null), [bilan])
  const lienExport = (fichier) => `${import.meta.env.VITE_API_URL ?? ''}/api/bilans/export/?${parametres}&fichier=${fichier}`

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-bold">Bilans</h1>
        {bilan && pret && (
          <div className="flex gap-2">
            <a href={lienExport('pdf')} className="rounded-xl bg-white px-4 py-2 text-sm font-semibold ring-1 ring-slate-300 hover:bg-slate-50">Exporter en PDF</a>
            <a href={lienExport('xlsx')} className="rounded-xl bg-white px-4 py-2 text-sm font-semibold ring-1 ring-slate-300 hover:bg-slate-50">Exporter en Excel</a>
          </div>
        )}
      </div>

      {/* Filtres : une seule rangée au-dessus des chiffres */}
      <div className="space-y-3">
        <div className="flex gap-1 overflow-x-auto pb-1" role="group" aria-label="Période">
          {PERIODES.map(([c, libelle]) => (
            <button key={c} onClick={() => setCode(c)} aria-pressed={code === c}
              className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ring-1 ${code === c ? 'bg-marque text-white ring-marque' : 'bg-white ring-slate-300 hover:bg-slate-50'}`}>
              {libelle}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-3">
          {code === 'libre' && (
            <>
              <label className="text-sm">Du <input type="date" value={du} onChange={(e) => setDu(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1" /></label>
              <label className="text-sm">Au <input type="date" value={au} onChange={(e) => setAu(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1" /></label>
            </>
          )}
          {estAdmin && pdvs.length > 1 && (
            <label className="text-sm">Point de vente{' '}
              <select value={pdv} onChange={(e) => setPdv(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1">
                <option value="">Tous</option>
                {pdvs.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
              </select>
            </label>
          )}
        </div>
      </div>

      <Message type="erreur">{erreur}</Message>
      {!pret && <Message>Choisissez la date de début et la date de fin.</Message>}

      {bilan && pret && (
        <>
          <p className="text-sm text-slate-600">
            {bilan.periode.libelle} · {bilan.point_de_vente?.nom ?? 'Tous les points de vente'} · comparé
            au {formatDate(bilan.comparaison.periode.du)} – {formatDate(bilan.comparaison.periode.au)} ·
            calculé le {formatDateHeure(bilan.calcule_le)}
          </p>

          {/* Le chiffre principal, en grand, avec l'évolution */}
          <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <p className="text-sm text-slate-600">Bénéfice (commissions)</p>
            <p className="text-4xl font-bold tabular-nums">{formatMontant(bilan.totaux.benefice)}</p>
            <p className="mt-1 text-sm">
              <Variation valeur={bilan.comparaison.variation_benefice} ecart={bilan.comparaison.ecart_benefice} />
              <span className="text-slate-500"> par rapport à la période précédente</span>
            </p>
          </section>

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tuile libelle="Volume traité" valeur={formatMontant(bilan.totaux.volume)}
              detail={`Dépôts ${formatMontant(bilan.totaux.depots)} · Retraits ${formatMontant(bilan.totaux.retraits)}`} />
            <Tuile libelle="Opérations" valeur={bilan.totaux.nombre.toLocaleString('fr-FR')}
              detail={`${bilan.totaux.annulees} annulée(s), exclue(s) des calculs`} />
            <Tuile libelle="Prêts accordés" valeur={formatMontant(bilan.totaux.prets)}
              detail={`Remboursements reçus ${formatMontant(bilan.totaux.remboursements)}`} />
            <Tuile libelle="Caisse en fin de période" valeur={formatMontant(bilan.situation_fin.caisse)} detail="Théorique, recalculée" />
          </div>

          {serie.valeurs.length > 1 && (
            <Carte titre={`Bénéfice par ${serie.unite}`}>
              <GraphiqueColonnes titre={`Bénéfice par ${serie.unite}`} etiquettes={serie.etiquettes} valeurs={serie.valeurs} />
            </Carte>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <Carte titre="Part du bénéfice par service">
              {bilan.par_service.length === 0
                ? <p className="text-sm text-slate-500">Aucune opération sur la période.</p>
                : <PartsBenefice services={bilan.par_service} />}
            </Carte>

            <Carte titre="Par employé">
              {bilan.par_employe.length === 0 ? <p className="text-sm text-slate-500">Aucune opération sur la période.</p> : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead><tr className="text-left text-slate-500">
                      <th className="py-1 font-medium">Employé</th>
                      <th className="py-1 text-right font-medium">Opér.</th>
                      <th className="py-1 text-right font-medium">Bénéfice</th>
                      <th className="py-1 text-right font-medium">Écart de caisse</th>
                    </tr></thead>
                    <tbody>
                      {bilan.par_employe.map((e) => (
                        <tr key={e.employe} className="border-t border-slate-100">
                          <td className="py-2">{e.nom}</td>
                          <td className="py-2 text-right tabular-nums">{e.nombre}</td>
                          <td className="py-2 text-right tabular-nums">{formatMontant(e.commissions)}</td>
                          <td className="py-2 text-right tabular-nums">
                            {e.clotures ? <Ecart valeur={e.ecart_cash} /> : <span className="text-slate-500">pas de clôture</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Carte>
          </div>

          <Carte titre="Détail par service">
            {bilan.par_service.length === 0 ? <p className="text-sm text-slate-500">Aucune opération sur la période.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-slate-500">
                    <th className="py-1 font-medium">Service</th>
                    <th className="py-1 text-right font-medium">Opér.</th>
                    <th className="py-1 text-right font-medium">Dépôts</th>
                    <th className="py-1 text-right font-medium">Retraits</th>
                    <th className="py-1 text-right font-medium">Commissions</th>
                  </tr></thead>
                  <tbody>
                    {bilan.par_service.map((s) => (
                      <tr key={s.service} className="border-t border-slate-100">
                        <td className="py-2"><PastilleService nom={s.nom} couleur={s.couleur} /></td>
                        <td className="py-2 text-right tabular-nums">{s.nombre}</td>
                        <td className="py-2 text-right tabular-nums">{formatMontant(s.depots)}</td>
                        <td className="py-2 text-right tabular-nums">{formatMontant(s.retraits)}</td>
                        <td className="py-2 text-right font-semibold tabular-nums">{formatMontant(s.commissions)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Carte>

          <Carte titre={`Soldes théoriques au ${formatDate(bilan.periode.au)}`}>
            <ul className="grid gap-x-6 sm:grid-cols-2">
              <li className="flex justify-between border-b border-slate-100 py-2 text-sm">
                <span className="font-semibold">Caisse (cash)</span>
                <span className="font-semibold tabular-nums">{formatMontant(bilan.situation_fin.caisse)}</span>
              </li>
              {bilan.situation_fin.soldes.map((s) => (
                <li key={s.service} className="flex justify-between border-b border-slate-100 py-2 text-sm">
                  <PastilleService nom={s.nom} couleur={s.couleur} />
                  <span className={`tabular-nums ${s.solde < 0 ? 'text-negatif' : ''}`}>{formatMontant(s.solde)}</span>
                </li>
              ))}
            </ul>
          </Carte>
        </>
      )}
    </div>
  )
}
