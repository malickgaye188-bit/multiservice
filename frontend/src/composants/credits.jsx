// Éléments d'affichage des prêts, partagés entre l'espace employé et l'administration.
import { formatDate, formatDateHeure, formatMontant, formatTelephone } from '../lib/format'

// Statut : toujours une icône + un texte (jamais la couleur seule).
const STATUTS = {
  EN_COURS: ['◷', 'En cours', 'bg-sky-50 text-sky-800'],
  EN_RETARD: ['⚠', 'En retard', 'bg-red-50 text-negatif'],
  SOLDE: ['✔', 'Soldé', 'bg-green-50 text-positif'],
  ANNULE: ['✖', 'Annulé', 'bg-slate-100 text-slate-600'],
}

export function StatutPret({ statut }) {
  const [icone, libelle, classes] = STATUTS[statut]
  return <span className={`rounded-full px-2 py-1 text-xs font-semibold ${classes}`}>{icone} {libelle}</span>
}

/** Fiche d'un prêt : montant, déjà remboursé, reste dû, et l'historique des remboursements. */
export function CartePret({ pret, actions, actionsRemboursement }) {
  const pourcentage = pret.montant ? Math.round((pret.rembourse / pret.montant) * 100) : 0
  return (
    <article className={`rounded-2xl bg-white p-4 shadow-sm ring-1 ${pret.statut === 'EN_RETARD' ? 'ring-red-300' : 'ring-slate-200'}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">{pret.client_nom}</p>
          {pret.client_telephone && <p className="text-sm text-slate-600">{formatTelephone(pret.client_telephone)}</p>}
          <p className="text-xs text-slate-500">
            Prêt n° {pret.id} du {formatDateHeure(pret.date)} par {pret.employe_nom}
            {pret.date_echeance && ` · échéance ${formatDate(pret.date_echeance)}`}
          </p>
        </div>
        <StatutPret statut={pret.statut} />
      </div>

      <dl className="mt-3 grid grid-cols-3 gap-2 text-center text-sm">
        <div><dt className="text-slate-500">Prêté</dt><dd className="font-semibold tabular-nums">{formatMontant(pret.montant)}</dd></div>
        <div><dt className="text-slate-500">Remboursé</dt><dd className="font-semibold tabular-nums text-positif">{formatMontant(pret.rembourse)}</dd></div>
        <div><dt className="text-slate-500">Reste dû</dt><dd className={`font-bold tabular-nums ${pret.reste > 0 ? 'text-negatif' : ''}`}>{formatMontant(pret.reste)}</dd></div>
      </dl>
      {pret.statut !== 'ANNULE' && (
        <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar"
          aria-valuenow={pourcentage} aria-valuemin={0} aria-valuemax={100} aria-label="Part remboursée">
          <div className="h-full bg-positif" style={{ width: `${pourcentage}%` }} />
        </div>
      )}
      {pret.note && <p className="mt-2 text-sm text-slate-600">Note : {pret.note}</p>}
      {pret.statut === 'ANNULE' && <p className="mt-2 text-sm text-negatif">Motif d&apos;annulation : {pret.motif_annulation}</p>}

      {pret.remboursements.length > 0 && (
        <ul className="mt-3 divide-y divide-slate-100 border-t border-slate-100 text-sm">
          {pret.remboursements.map((r) => (
            <li key={r.id} className={`flex flex-wrap items-center justify-between gap-2 py-2 ${r.statut === 'ANNULEE' ? 'text-slate-400' : ''}`}>
              <span>
                <span className={r.statut === 'ANNULEE' ? 'line-through' : ''}>
                  Remboursement {formatMontant(r.montant)}
                </span>{' '}
                <span className="text-xs">· {formatDateHeure(r.date)} · {r.employe_nom}</span>
                {r.statut === 'ANNULEE' && <span className="block text-xs text-negatif">✖ Annulé : {r.motif_annulation}</span>}
              </span>
              {r.statut !== 'ANNULEE' && actionsRemboursement?.(r)}
            </li>
          ))}
        </ul>
      )}
      {actions && <div className="mt-3 flex flex-wrap gap-2">{actions}</div>}
    </article>
  )
}
