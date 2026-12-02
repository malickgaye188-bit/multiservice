// Petits composants d'interface réutilisés partout (style homogène).

export function Bouton({ variante = 'principal', className = '', ...props }) {
  const styles = {
    principal: 'bg-marque text-white hover:bg-marque-fonce disabled:opacity-50',
    secondaire: 'bg-white text-slate-800 ring-1 ring-slate-300 hover:bg-slate-50',
    danger: 'bg-white text-negatif ring-1 ring-red-300 hover:bg-red-50',
  }
  return (
    <button
      className={`min-h-11 rounded-xl px-4 py-2 font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-marque ${styles[variante]} ${className}`}
      {...props}
    />
  )
}

export function Champ({ libelle, erreur, id, ...props }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">
        {libelle}
      </label>
      <input
        id={id}
        className={`block min-h-11 w-full rounded-xl border bg-white px-3 py-2 text-base outline-none focus:ring-2 focus:ring-marque ${erreur ? 'border-negatif' : 'border-slate-300'}`}
        aria-invalid={Boolean(erreur)}
        {...props}
      />
      {erreur && <p className="mt-1 text-sm text-negatif">⚠ {erreur}</p>}
    </div>
  )
}

/** Message d'état. Le sens n'est jamais porté par la couleur seule : il y a toujours une icône et un texte. */
export function Message({ type = 'info', children }) {
  if (!children) return null
  const styles = {
    info: ['ℹ', 'bg-sky-50 text-sky-900 ring-sky-200'],
    succes: ['✔', 'bg-green-50 text-positif ring-green-200'],
    erreur: ['✖', 'bg-red-50 text-negatif ring-red-200'],
  }
  const [icone, classes] = styles[type]
  return (
    <p role={type === 'erreur' ? 'alert' : 'status'} className={`rounded-xl px-4 py-3 text-sm ring-1 ${classes}`}>
      <span aria-hidden="true">{icone} </span>
      {children}
    </p>
  )
}

export function Carte({ titre, children, className = '' }) {
  return (
    <section className={`rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:p-6 ${className}`}>
      {titre && <h2 className="mb-4 text-lg font-semibold">{titre}</h2>}
      {children}
    </section>
  )
}

/**
 * Champ de montant en francs CFA : n'accepte que des chiffres et affiche
 * les milliers séparés (« 50 000 »). La valeur transmise est un entier.
 */
export function ChampMontant({ libelle, valeur, onChange, id, erreur, aide, ...props }) {
  const affiche = valeur === '' || valeur == null ? '' : new Intl.NumberFormat('fr-FR').format(valeur)
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-slate-700">{libelle}</label>
      <div className="relative">
        <input id={id} inputMode="numeric" autoComplete="off" value={affiche}
          onChange={(e) => {
            const chiffres = e.target.value.replace(/\D/g, '').slice(0, 9)
            onChange(chiffres === '' ? '' : Number(chiffres))
          }}
          className={`block min-h-12 w-full rounded-xl border bg-white py-2 pl-3 pr-16 text-right text-xl font-semibold tabular-nums outline-none focus:ring-2 focus:ring-marque ${erreur ? 'border-negatif' : 'border-slate-300'}`}
          aria-invalid={Boolean(erreur)} {...props} />
        <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-slate-500">F CFA</span>
      </div>
      {aide && !erreur && <p className="mt-1 text-xs text-slate-500">{aide}</p>}
      {erreur && <p className="mt-1 text-sm text-negatif">⚠ {erreur}</p>}
    </div>
  )
}

/** Nom d'un service avec sa pastille de couleur (la couleur n'est jamais seule). */
export function PastilleService({ nom, couleur }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span aria-hidden="true" className="size-3 shrink-0 rounded-full" style={{ backgroundColor: couleur }} />
      {nom}
    </span>
  )
}

/** Fenêtre de confirmation accessible (modale). */
export function Modale({ titre, children, onFermer }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 p-4 sm:items-center"
      role="dialog" aria-modal="true" aria-label={titre}
      onKeyDown={(e) => e.key === 'Escape' && onFermer?.()}>
      <div className="max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-2xl bg-white p-5 shadow-xl">
        <h2 className="mb-3 text-lg font-semibold">{titre}</h2>
        {children}
      </div>
    </div>
  )
}
