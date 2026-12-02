// Affichage des écarts de caisse : écart = réel constaté − théorique.
// Le sens n'est jamais porté par la couleur seule : icône + signe + texte.
import { formatMontant, formatSigne } from '../lib/format'
import { PastilleService } from './ui'

export function Ecart({ valeur }) {
  if (valeur === 0) return <span className="font-semibold text-positif"><span aria-hidden="true">✔ </span>0 F CFA</span>
  return (
    <span className="font-semibold text-negatif">
      <span aria-hidden="true">✖ </span>{formatSigne(valeur)}
      <span className="sr-only">{valeur < 0 ? ' (manquant)' : ' (excédent)'}</span>
    </span>
  )
}

export function TableauEcarts({ lignes }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-slate-500">
            <th className="py-1 font-medium">Compte</th>
            <th className="py-1 text-right font-medium">Théorique</th>
            <th className="py-1 text-right font-medium">Réel</th>
            <th className="py-1 text-right font-medium">Écart</th>
          </tr>
        </thead>
        <tbody>
          {lignes.map((l) => (
            <tr key={l.service ?? 'cash'} className="border-t border-slate-100">
              <td className="py-2">{l.couleur ? <PastilleService nom={l.cible} couleur={l.couleur} /> : l.cible}</td>
              <td className="py-2 pl-2 text-right tabular-nums whitespace-nowrap">{formatMontant(l.theorique)}</td>
              <td className="py-2 pl-2 text-right tabular-nums whitespace-nowrap">{formatMontant(l.reel)}</td>
              <td className="py-2 pl-2 text-right tabular-nums whitespace-nowrap"><Ecart valeur={l.ecart} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
