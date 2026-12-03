import { Link } from 'react-router'

// Niveau d'une alerte : toujours icône + texte (jamais la couleur seule).
const NIVEAUX = {
  CRITIQUE: ['✖', 'Critique', 'bg-red-50 text-negatif ring-red-200'],
  ATTENTION: ['⚠', 'Attention', 'bg-amber-50 text-amber-800 ring-amber-200'],
  INFO: ['ℹ', 'Information', 'bg-sky-50 text-sky-900 ring-sky-200'],
}

export function BadgeNiveau({ niveau }) {
  const [icone, libelle, classes] = NIVEAUX[niveau] ?? NIVEAUX.INFO
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${classes}`}>
      <span aria-hidden="true">{icone}</span>{libelle}
    </span>
  )
}

/** Où aller pour agir sur l'alerte. */
function lienAlerte(a, estAdmin) {
  if (a.type === 'ECART_CAISSE') return ['/admin/controles', 'Voir les contrôles']
  if (a.type === 'PRET_EN_RETARD') return ['/admin/clients', 'Voir les clients']
  if (a.type === 'SOLDE_BAS') return estAdmin ? ['/admin/services', 'Approvisionner'] : null
  return ['/admin/operations', 'Voir les transactions']
}

/** Lien d'action d'une alerte (rien si l'utilisateur ne peut pas agir). */
export function LienAlerte({ alerte, estAdmin }) {
  const lien = lienAlerte(alerte, estAdmin)
  if (!lien) return null
  return <Link to={lien[0]} className="text-xs font-medium text-marque underline">{lien[1]}</Link>
}
