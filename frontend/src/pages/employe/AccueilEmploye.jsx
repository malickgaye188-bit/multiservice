// Espace employé : ouverture de caisse, saisie, récapitulatif et opérations du jour.
import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../../auth/contexte'
import { Bouton, Carte, ChampMontant, Message, PastilleService } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatHeure, formatMontant } from '../../lib/format'
import { FormulaireCloture, ResultatCloture } from './ClotureCaisse'
import SaisieOperation from './SaisieOperation'

function OuvertureCaisse({ onOuverte }) {
  const [montant, setMontant] = useState('')
  const [erreur, setErreur] = useState('')
  async function ouvrir(e) {
    e.preventDefault()
    try {
      await api('/caisse/ouvrir/', { methode: 'POST', corps: { caisse_ouverture: montant === '' ? 0 : montant } })
      onOuverte()
    } catch (err) {
      setErreur(err.message)
    }
  }
  return (
    <Carte titre="Ouvrir ma caisse">
      <form onSubmit={ouvrir} className="space-y-4">
        <p className="text-sm text-slate-600">Comptez le cash que vous prenez en charge et saisissez le montant.</p>
        <ChampMontant id="ouverture" libelle="Cash pris en charge" valeur={montant} onChange={setMontant} />
        <Message type="erreur">{erreur}</Message>
        <Bouton type="submit" className="w-full">Ouvrir la caisse</Bouton>
      </form>
    </Carte>
  )
}

export default function AccueilEmploye() {
  const { utilisateur } = useAuth()
  const [caisse, setCaisse] = useState(null)
  const [services, setServices] = useState([])
  const [operations, setOperations] = useState([])
  const [erreur, setErreur] = useState('')
  const [ecartsCloture, setEcartsCloture] = useState(null)

  const charger = useCallback(async () => {
    try {
      const [c, s, o] = await Promise.all([api('/caisse/'), api('/services/'), api('/operations/?taille=200')])
      setCaisse(c); setServices(s); setOperations(o.results)
    } catch (e) {
      setErreur(e.message)
    }
  }, [])

  useEffect(() => {
    Promise.resolve().then(charger)
  }, [charger])

  if (ecartsCloture) return <ResultatCloture ecarts={ecartsCloture} onContinuer={() => { setEcartsCloture(null); charger() }} />
  if (!caisse) return <p className="text-slate-500">{erreur || 'Chargement…'}</p>
  if (!caisse.session) return <OuvertureCaisse onOuverte={charger} />

  return (
    <div className="space-y-4">
      {/* Chiffre le plus important de l'écran, en grand */}
      <section className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        <p className="text-sm text-slate-600">Caisse théorique de {utilisateur.prenom}</p>
        <p className="text-3xl font-bold tabular-nums">{formatMontant(caisse.caisse_theorique)}</p>
        <p className="text-sm text-positif">Commissions du jour : + {formatMontant(caisse.commissions)}</p>
        {(caisse.prets > 0 || caisse.remboursements > 0) && (
          <p className="text-sm text-slate-600">
            Prêts accordés : − {formatMontant(caisse.prets)} · Remboursements reçus : + {formatMontant(caisse.remboursements)}
          </p>
        )}
      </section>

      <Carte titre="Nouvelle opération">
        <SaisieOperation services={services} onEnregistree={charger} />
      </Carte>

      {caisse.par_service.length > 0 && (
        <Carte titre="Total par service">
          <ul className="divide-y divide-slate-100">
            {caisse.par_service.map((t) => (
              <li key={t.service} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <span className="font-semibold"><PastilleService nom={t.nom} couleur={t.couleur} /></span>
                <span className="tabular-nums text-slate-700">
                  Dépôts {formatMontant(t.depots)} · Retraits {formatMontant(t.retraits)} · Comm. {formatMontant(t.commissions)}
                </span>
              </li>
            ))}
          </ul>
        </Carte>
      )}

      <Carte titre={`Mes opérations du jour (${operations.length})`}>
        {operations.length === 0 ? (
          <p className="text-sm text-slate-500">Aucune opération pour l&apos;instant.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {operations.map((o) => (
              <li key={o.id} className={`flex items-center justify-between gap-2 py-2 text-sm ${o.statut === 'ANNULEE' ? 'text-slate-400 line-through' : ''}`}>
                <span className="min-w-0">
                  <span className="mr-2 tabular-nums text-slate-500">{formatHeure(o.date_operation)}</span>
                  <PastilleService nom={o.service_nom ? `${o.type_libelle} ${o.service_nom}` : o.type_libelle} couleur={o.service_couleur ?? '#64748b'} />
                  {o.statut === 'ANNULEE' && <span className="ml-2 no-underline">(annulée)</span>}
                </span>
                <span className="shrink-0 font-semibold tabular-nums">{formatMontant(o.montant)}</span>
              </li>
            ))}
          </ul>
        )}
      </Carte>

      <FormulaireCloture services={services} onCloturee={setEcartsCloture} />
    </div>
  )
}
