// Graphique en colonnes (une seule série) avec Chart.js.
// Règles de lisibilité appliquées :
//  - une seule teinte (la couleur principale), pas de légende : le titre dit ce qui est tracé ;
//  - colonnes fines (24 px max) à bout arrondi, grille fine et discrète ;
//  - infobulle au survol et au clavier : la valeur d'abord, la date ensuite ;
//  - un tableau des mêmes données est toujours disponible (accessibilité).
import {
  BarController, BarElement, CategoryScale, Chart, LinearScale, Tooltip,
} from 'chart.js'
import { useEffect, useRef } from 'react'
import { formatMontant } from '../lib/format'

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip)

const COULEUR = '#047857'
const GRILLE = '#e7e7e7'
const ENCRE_SECONDAIRE = '#666666'

/** Graduations lisibles : 0 / 1 000 / 2 000, puis 10 k / 20 k au-delà de 10 000. */
const nombre = new Intl.NumberFormat('fr-FR', { useGrouping: 'always' })
function graduation(valeur) {
  if (valeur >= 1_000_000) return `${nombre.format(valeur / 1_000_000)} M`
  if (valeur >= 10_000) return `${nombre.format(valeur / 1_000)} k`
  return nombre.format(valeur)
}

export default function GraphiqueColonnes({ etiquettes, valeurs, titre, libelleValeur = 'Bénéfice' }) {
  const canevas = useRef(null)

  useEffect(() => {
    const graphique = new Chart(canevas.current, {
      type: 'bar',
      data: {
        labels: etiquettes,
        datasets: [{
          label: libelleValeur,
          data: valeurs,
          backgroundColor: COULEUR,
          hoverBackgroundColor: '#059669',
          maxBarThickness: 24,
          borderRadius: { topLeft: 4, topRight: 4 },
          borderSkipped: 'bottom',
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false }, // la colonne entière répond au survol
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: '#ffffff',
            titleColor: ENCRE_SECONDAIRE,
            bodyColor: '#191919',
            bodyFont: { weight: 'bold', size: 14 },
            borderColor: 'rgba(11,11,11,0.10)',
            borderWidth: 1,
            displayColors: false,
            padding: 10,
            callbacks: {
              // Valeur en premier (forte), date en second (discrète).
              title: (elements) => formatMontant(elements[0].parsed.y),
              label: (element) => element.label,
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            border: { color: '#c2c2c2' },
            ticks: { color: ENCRE_SECONDAIRE, maxRotation: 0, autoSkipPadding: 12 },
          },
          y: {
            beginAtZero: true,
            grid: { color: GRILLE, lineWidth: 1 },
            border: { display: false },
            ticks: { color: ENCRE_SECONDAIRE, callback: graduation, maxTicksLimit: 5 },
          },
        },
      },
    })
    return () => graphique.destroy()
  }, [etiquettes, valeurs, libelleValeur])

  return (
    <figure>
      <div className="relative h-56">
        <canvas ref={canevas} role="img" aria-label={`${titre} : graphique en colonnes, détail dans le tableau ci-dessous`} />
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-slate-600">Voir le tableau des valeurs</summary>
        <table className="mt-2 w-full text-left">
          <thead><tr className="text-slate-500"><th className="py-1 font-medium">Période</th><th className="py-1 text-right font-medium">{libelleValeur}</th></tr></thead>
          <tbody>
            {etiquettes.map((e, i) => (
              <tr key={e} className="border-t border-slate-100">
                <td className="py-1">{e}</td>
                <td className="py-1 text-right tabular-nums">{formatMontant(valeurs[i])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}
