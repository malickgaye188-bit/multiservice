// Tableau de bord en direct (administrateur, gérant).
// Les chiffres sont recalculés par le serveur à chaque rafraîchissement
// (toutes les 15 s par défaut, seulement quand l'onglet est visible).
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useAuth } from '../../auth/contexte'
import { BadgeNiveau, LienAlerte } from '../../composants/alertes'
import { Carte, Message, PastilleService } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDateHeure, formatHeure, formatMontant, formatSigne } from '../../lib/format'
import { useRafraichissement } from '../../lib/useRafraichissement'

const ETATS = {
  NEGATIF: ['✖ Négatif', 'text-negatif'],
  BAS: ['⚠ Bas', 'text-amber-800'],
}

function Tuile({ libelle, valeur, detail, lien }) {
  const contenu = (
    <>
      <p className="text-sm text-slate-600">{libelle}</p>
      <p className="text-xl font-bold tabular-nums">{valeur}</p>
      {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
    </>
  )
  const classes = 'block rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200'
  return lien ? <Link to={lien} className={`${classes} hover:ring-marque`}>{contenu}</Link> : <div className={classes}>{contenu}</div>
}

function ComparaisonHier({ aujourdhui, hier }) {
  const ecart = aujourdhui.benefice - hier.benefice
  if (hier.variation_benefice === null) {
    return <span className="text-slate-500">Hier à la même heure : {formatMontant(hier.benefice)}</span>
  }
  return (
    <span>
      <span className={ecart >= 0 ? 'text-positif' : 'text-negatif'}>
        <span aria-hidden="true">{ecart >= 0 ? '▲' : '▼'} </span>
        {formatSigne(ecart)} ({hier.variation_benefice > 0 ? '+' : ''}{hier.variation_benefice.toLocaleString('fr-FR')} %)
      </span>
      <span className="text-slate-500"> par rapport à hier à la même heure</span>
    </span>
  )
}

export default function TableauDeBord() {
  const { utilisateur } = useAuth()
  const estAdmin = utilisateur.role === 'ADMIN'
  const [pdv, setPdv] = useState('')
  const [pdvs, setPdvs] = useState([])
  const [t, setT] = useState(null)
  const [secondes, setSecondes] = useState(15)

  useEffect(() => {
    if (estAdmin) api('/points-de-vente/').then(setPdvs).catch(() => {})
  }, [estAdmin])

  const charger = useCallback(async () => {
    const d = await api(`/tableau-de-bord/${pdv ? `?point_de_vente=${pdv}` : ''}`)
    setT(d)
    setSecondes(d.rafraichissement_secondes)
  }, [pdv])
  const { majLe, erreur, actualiser } = useRafraichissement(charger, secondes)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Tableau de bord</h1>
          <p className="flex items-center gap-2 text-sm text-slate-600" aria-live="polite">
            <span aria-hidden="true" className="size-2 rounded-full bg-positif motion-safe:animate-pulse" />
            En direct{majLe && ` · mis à jour à ${majLe.toLocaleTimeString('fr-FR', { timeZone: 'Africa/Dakar' })}`}
            <button onClick={actualiser} className="font-medium text-marque underline">Actualiser</button>
          </p>
        </div>
        {estAdmin && pdvs.length > 1 && (
          <label className="text-sm">Point de vente{' '}
            <select value={pdv} onChange={(e) => setPdv(e.target.value)} className="ml-1 rounded-lg border border-slate-300 px-2 py-1">
              <option value="">Tous</option>
              {pdvs.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
            </select>
          </label>
        )}
      </div>

      {estAdmin && !utilisateur.totp_active && (
        <Message type="erreur">La double authentification n&apos;est pas active sur ce compte.</Message>
      )}
      <Message type="erreur">{erreur && `Mise à jour impossible : ${erreur}. Les chiffres affichés peuvent être anciens.`}</Message>

      {!t ? <p className="text-slate-500">Chargement…</p> : (
        <>
          {t.alertes.a_traiter > 0 && (
            <section className="rounded-2xl bg-white p-4 shadow-sm ring-2 ring-red-200" aria-labelledby="titre-alertes">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h2 id="titre-alertes" className="font-semibold">
                  {t.alertes.a_traiter} alerte(s) à traiter
                  {t.alertes.critiques > 0 && <span className="text-negatif"> dont {t.alertes.critiques} critique(s)</span>}
                </h2>
                <Link to="/admin/alertes" className="text-sm font-semibold text-marque underline">Toutes les alertes →</Link>
              </div>
              <ul className="divide-y divide-slate-100">
                {t.alertes.dernieres.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                    <BadgeNiveau niveau={a.niveau} />
                    <span className="order-last min-w-0 basis-full sm:order-none sm:flex-1 sm:basis-auto">{a.message}</span>
                    <span className="ml-auto"><LienAlerte alerte={a} estAdmin={estAdmin} /></span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <p className="text-sm text-slate-600">Bénéfice du jour (commissions){t.point_de_vente && ` · ${t.point_de_vente.nom}`}</p>
            <p className="text-4xl font-bold tabular-nums">{formatMontant(t.aujourdhui.benefice)}</p>
            <p className="mt-1 text-sm"><ComparaisonHier aujourdhui={t.aujourdhui} hier={t.hier_meme_heure} /></p>
          </section>

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Tuile libelle="Caisse (cash) théorique" valeur={formatMontant(t.caisse)} detail="Tous les guichets du point de vente" />
            <Tuile libelle="Volume du jour" valeur={formatMontant(t.aujourdhui.volume)}
              detail={`Dépôts ${formatMontant(t.aujourdhui.depots)} · Retraits ${formatMontant(t.aujourdhui.retraits)}`} />
            <Tuile libelle="Opérations du jour" valeur={t.aujourdhui.nombre.toLocaleString('fr-FR')}
              detail={`${t.aujourdhui.annulees} annulée(s)`} lien="/admin/operations" />
            <Tuile libelle="Dû par les clients" valeur={formatMontant(t.credits.total_du)} lien="/admin/clients"
              detail={t.credits.prets_en_retard > 0
                ? `⚠ ${t.credits.prets_en_retard} prêt(s) en retard : ${formatMontant(t.credits.montant_en_retard)}`
                : 'Aucun prêt en retard'} />
          </div>

          <Carte titre="Soldes des services (théoriques)">
            <ul className="grid gap-x-6 sm:grid-cols-2">
              {t.soldes.map((s) => {
                const etat = ETATS[s.etat]
                return (
                  <li key={s.service} className="flex items-center justify-between gap-2 border-b border-slate-100 py-2 text-sm">
                    <PastilleService nom={s.nom} couleur={s.couleur} />
                    <span className="text-right tabular-nums">
                      <span className={etat ? `font-semibold ${etat[1]}` : ''}>{formatMontant(s.solde)}</span>
                      {etat && <span className={`block text-xs font-semibold ${etat[1]}`}>{etat[0]}{s.etat === 'BAS' && ` (seuil ${formatMontant(s.seuil_alerte)})`}</span>}
                    </span>
                  </li>
                )
              })}
            </ul>
          </Carte>

          <div className="grid gap-4 lg:grid-cols-2">
            <Carte titre={`Caisses ouvertes (${t.caisses_ouvertes.length})`}>
              {t.caisses_ouvertes.length === 0 ? <p className="text-sm text-slate-500">Aucune caisse ouverte.</p> : (
                <ul className="divide-y divide-slate-100">
                  {t.caisses_ouvertes.map((c) => (
                    <li key={c.session} className="flex items-center justify-between gap-2 py-2 text-sm">
                      <span className="min-w-0">
                        <span className="font-semibold">{c.employe_nom}</span>
                        <span className="block text-slate-500">
                          Ouverte à {formatHeure(c.ouverte_le)} · {c.nombre} opération(s) · + {formatMontant(c.commissions)}
                        </span>
                      </span>
                      <span className="shrink-0 text-right font-semibold tabular-nums">{formatMontant(c.caisse_theorique)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Carte>

            <Carte titre="Bénéfice du jour par employé">
              {t.par_employe.length === 0 ? <p className="text-sm text-slate-500">Aucune opération aujourd&apos;hui.</p> : (
                <ul className="divide-y divide-slate-100">
                  {t.par_employe.map((e) => (
                    <li key={e.employe} className="flex items-center justify-between gap-2 py-2 text-sm">
                      <span>{e.nom} <span className="text-slate-500">· {e.nombre} opér.</span></span>
                      <span className="font-semibold tabular-nums">{formatMontant(e.commissions)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Carte>
          </div>

          <Carte titre="Dernières opérations">
            {t.dernieres_operations.length === 0 ? <p className="text-sm text-slate-500">Aucune opération aujourd&apos;hui.</p> : (
              <ul className="divide-y divide-slate-100">
                {t.dernieres_operations.map((o) => (
                  <li key={o.id} className={`flex items-center justify-between gap-2 py-2 text-sm ${o.statut === 'ANNULEE' ? 'text-slate-400 line-through' : ''}`}>
                    <span className="min-w-0">
                      <span className="mr-2 tabular-nums text-slate-500">{formatHeure(o.date_operation)}</span>
                      <PastilleService nom={o.service_nom ? `${o.type_libelle} ${o.service_nom}` : o.type_libelle} couleur={o.service_couleur ?? '#64748b'} />
                      <span className="ml-2 text-slate-500">· {o.employe_nom}</span>
                    </span>
                    <span className="shrink-0 font-semibold tabular-nums">{formatMontant(o.montant)}</span>
                  </li>
                ))}
              </ul>
            )}
            <Link to="/admin/operations" className="mt-3 inline-block text-sm font-semibold text-marque underline">Toutes les transactions →</Link>
          </Carte>
          <p className="text-xs text-slate-500">Calculé le {formatDateHeure(t.calcule_le)} à partir des opérations enregistrées.</p>
        </>
      )}
    </div>
  )
}
