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
