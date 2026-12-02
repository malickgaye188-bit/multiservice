// Paramétrage des services : nom, couleur, activation, seuils, barème de commission,
// soldes de départ, approvisionnement / rapatriement. Réservé à l'administrateur.
import { useCallback, useEffect, useState } from 'react'
import { Bouton, Carte, Champ, ChampMontant, Message, Modale, PastilleService } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatDate, formatMontant } from '../../lib/format'

const SERVICE_VIDE = { nom: '', code: '', couleur: '#2563EB', ordre: 0, actif: true, seuil_alerte_solde: 0, seuil_confirmation: 500000 }
const premier = (v) => (Array.isArray(v) ? v[0] : v)
const aujourdhui = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Africa/Dakar' }).format(new Date())

function FormulaireService({ initial, onFini }) {
  const [s, setS] = useState(initial)
  const [erreurs, setErreurs] = useState({})
  const maj = (k) => (e) => setS({ ...s, [k]: e.target.value })
  async function enregistrer(e) {
    e.preventDefault()
    try {
      const corps = { nom: s.nom, code: s.code, couleur: s.couleur, ordre: Number(s.ordre) || 0, actif: s.actif,
        seuil_alerte_solde: s.seuil_alerte_solde || 0, seuil_confirmation: s.seuil_confirmation || 0 }
      await api(s.id ? `/services/${s.id}/` : '/services/', { methode: s.id ? 'PATCH' : 'POST', corps })
      onFini(s.id ? 'Service modifié.' : 'Service ajouté.')
    } catch (err) {
      setErreurs(err.donnees)
    }
  }
  return (
    <form onSubmit={enregistrer} className="grid gap-3 sm:grid-cols-2">
      <Champ id="s-nom" libelle="Nom" required value={s.nom} onChange={maj('nom')} erreur={premier(erreurs.nom)} />
      <Champ id="s-code" libelle="Code court (ex. wave)" required pattern="[a-z0-9-]+" value={s.code}
        onChange={maj('code')} erreur={premier(erreurs.code)} />
      <div>
        <label htmlFor="s-couleur" className="mb-1 block text-sm font-medium text-slate-700">Couleur</label>
        <div className="flex items-center gap-2">
          <input id="s-couleur" type="color" value={s.couleur} onChange={maj('couleur')} className="h-11 w-16 rounded-lg border" />
          <span className="text-sm tabular-nums">{s.couleur}</span>
        </div>
        {erreurs.couleur && <p className="text-sm text-negatif">⚠ {premier(erreurs.couleur)}</p>}
      </div>
      <Champ id="s-ordre" libelle="Ordre d'affichage" type="number" min="0" value={s.ordre} onChange={maj('ordre')} />
      <ChampMontant id="s-alerte" libelle="Alerte si le solde passe sous" valeur={s.seuil_alerte_solde}
        onChange={(v) => setS({ ...s, seuil_alerte_solde: v })} />
      <ChampMontant id="s-confirm" libelle="Confirmation au-dessus de" valeur={s.seuil_confirmation}
        onChange={(v) => setS({ ...s, seuil_confirmation: v })} />
      <label className="flex items-center gap-2 text-sm sm:col-span-2">
        <input type="checkbox" checked={s.actif} onChange={(e) => setS({ ...s, actif: e.target.checked })} className="size-5" />
        Service actif (un service inactif ne reçoit plus d&apos;opérations)
      </label>
      <div className="flex gap-2 sm:col-span-2">
        <Bouton type="submit">Enregistrer</Bouton>
        <Bouton type="button" variante="secondaire" onClick={() => onFini('')}>Annuler</Bouton>
      </div>
    </form>
  )
}

function Bareme({ service, onChange }) {
  const [t, setT] = useState({ type_operation: 'DEPOT', montant_min: 1, montant_max: '', commission_fixe: 0, taux_pour_10000: 0 })
  const [erreur, setErreur] = useState('')
  async function ajouter(e) {
    e.preventDefault()
    try {
      await api('/baremes/', { methode: 'POST', corps: { ...t, service: service.id, montant_max: t.montant_max === '' ? null : t.montant_max } })
      setErreur('')
      onChange()
    } catch (err) { setErreur(err.message) }
  }
  async function supprimer(id) {
    if (!window.confirm('Supprimer cette tranche du barème ?')) return
    await api(`/baremes/${id}/`, { methode: 'DELETE' })
    onChange()
  }
  return (
    <div className="space-y-3">
      {service.baremes.length === 0 && <p className="text-sm text-slate-500">Aucune tranche : la commission sera saisie à la main.</p>}
      <ul className="space-y-1 text-sm">
        {service.baremes.map((b) => (
          <li key={b.id} className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2">
            <span>
              <strong>{b.type_operation === 'DEPOT' ? 'Dépôt' : 'Retrait'}</strong>{' '}
              de {formatMontant(b.montant_min)} à {b.montant_max === null ? '∞' : formatMontant(b.montant_max)} :{' '}
              {b.commission_fixe > 0 && formatMontant(b.commission_fixe)}
              {b.commission_fixe > 0 && b.taux_pour_10000 > 0 && ' + '}
              {b.taux_pour_10000 > 0 && `${(b.taux_pour_10000 / 100).toLocaleString('fr-FR')} %`}
              {b.commission_fixe === 0 && b.taux_pour_10000 === 0 && '0 F'}
            </span>
            <button onClick={() => supprimer(b.id)} className="text-negatif underline">Supprimer</button>
          </li>
        ))}
      </ul>
      <form onSubmit={ajouter} className="grid grid-cols-2 gap-2 rounded-xl border border-dashed border-slate-300 p-3">
        <div className="col-span-2">
          <label htmlFor="b-type" className="mb-1 block text-sm font-medium">Nouvelle tranche</label>
          <select id="b-type" value={t.type_operation} onChange={(e) => setT({ ...t, type_operation: e.target.value })}
            className="block min-h-11 w-full rounded-xl border border-slate-300 px-2">
            <option value="DEPOT">Dépôt</option><option value="RETRAIT">Retrait</option>
          </select>
        </div>
        <ChampMontant id="b-min" libelle="De" valeur={t.montant_min} onChange={(v) => setT({ ...t, montant_min: v })} />
        <ChampMontant id="b-max" libelle="À (vide = ∞)" valeur={t.montant_max} onChange={(v) => setT({ ...t, montant_max: v })} />
        <ChampMontant id="b-fixe" libelle="Commission fixe" valeur={t.commission_fixe} onChange={(v) => setT({ ...t, commission_fixe: v })} />
        <Champ id="b-taux" libelle="Taux (%)" type="number" min="0" step="0.01" value={t.taux_pour_10000 / 100}
          onChange={(e) => setT({ ...t, taux_pour_10000: Math.round(Number(e.target.value) * 100) })} />
        <div className="col-span-2"><Message type="erreur">{erreur}</Message></div>
        <Bouton type="submit" variante="secondaire" className="col-span-2">+ Ajouter la tranche</Bouton>
      </form>
    </div>
  )
}

function MouvementService({ service, pointsDeVente, onFini }) {
  const [type, setType] = useState('APPRO')
  const [montant, setMontant] = useState('')
  const [pdv, setPdv] = useState(pointsDeVente[0]?.id ?? '')
  const [reference, setReference] = useState('')
  const [cle] = useState(() => crypto.randomUUID())
  const [erreur, setErreur] = useState('')
  async function envoyer(confirme) {
    try {
      await api('/operations/', { methode: 'POST', corps: { cle_idempotence: cle, type, service: service.id, montant: montant || 0, commission: 0, point_de_vente: pdv, reference, confirme } })
      onFini(`${type === 'APPRO' ? 'Approvisionnement' : 'Rapatriement'} ${service.nom} enregistré.`)
    } catch (err) {
      if (err.statut === 409 && window.confirm(`${err.donnees.avertissements.join('\n')}\n\nConfirmer ?`)) return envoyer(true)
      setErreur(err.message)
    }
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); envoyer(false) }} className="space-y-3">
      <p className="text-sm text-slate-600">Approvisionner : le cash de la caisse paie le rechargement du service. Rapatrier : l&apos;argent du service revient en cash.</p>
      <div className="grid grid-cols-2 gap-2">
        {[['APPRO', 'Approvisionner (+)'], ['RAPATRIEMENT', 'Rapatrier (−)']].map(([v, l]) => (
          <button key={v} type="button" aria-pressed={type === v} onClick={() => setType(v)}
            className={`min-h-11 rounded-xl border-2 font-semibold ${type === v ? 'border-marque bg-marque text-white' : 'border-slate-300'}`}>{l}</button>
        ))}
      </div>
      <div>
        <label htmlFor="m-pdv" className="mb-1 block text-sm font-medium">Point de vente</label>
        <select id="m-pdv" value={pdv} onChange={(e) => setPdv(e.target.value)} className="block min-h-11 w-full rounded-xl border border-slate-300 px-2">
          {pointsDeVente.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
        </select>
      </div>
      <ChampMontant id="m-montant" libelle="Montant" valeur={montant} onChange={setMontant} />
      <Champ id="m-ref" libelle="Référence (facultatif)" value={reference} onChange={(e) => setReference(e.target.value)} />
      <Message type="erreur">{erreur}</Message>
      <div className="flex gap-2">
        <Bouton type="submit">Enregistrer</Bouton>
        <Bouton type="button" variante="secondaire" onClick={() => onFini('')}>Fermer</Bouton>
      </div>
    </form>
  )
}

function SoldesDepart({ services, pointsDeVente }) {
  const [liste, setListe] = useState([])
  const [f, setF] = useState({ service: '', montant: '', date_effet: aujourdhui(), point_de_vente: pointsDeVente[0]?.id ?? '' })
  const [message, setMessage] = useState({ type: 'info', texte: '' })
  const charger = useCallback(() => api('/soldes-depart/').then(setListe), [])
  useEffect(() => { Promise.resolve().then(charger) }, [charger])
  async function ajouter(e) {
    e.preventDefault()
    try {
      await api('/soldes-depart/', { methode: 'POST', corps: { ...f, service: f.service || null, montant: f.montant || 0 } })
      setMessage({ type: 'succes', texte: 'Solde de départ enregistré.' })
      charger()
    } catch (err) { setMessage({ type: 'erreur', texte: err.message }) }
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Point de départ des calculs. Les opérations à partir de cette date s&apos;y ajoutent.</p>
      <form onSubmit={ajouter} className="grid gap-2 sm:grid-cols-4">
        <div>
          <label htmlFor="sd-service" className="mb-1 block text-sm font-medium">Compte</label>
          <select id="sd-service" value={f.service} onChange={(e) => setF({ ...f, service: e.target.value })}
            className="block min-h-11 w-full rounded-xl border border-slate-300 px-2">
            <option value="">Caisse (cash)</option>
            {services.map((s) => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="sd-pdv" className="mb-1 block text-sm font-medium">Point de vente</label>
          <select id="sd-pdv" value={f.point_de_vente} onChange={(e) => setF({ ...f, point_de_vente: e.target.value })}
            className="block min-h-11 w-full rounded-xl border border-slate-300 px-2">
            {pointsDeVente.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
          </select>
        </div>
        <ChampMontant id="sd-montant" libelle="Montant" valeur={f.montant} onChange={(v) => setF({ ...f, montant: v })} />
        <Champ id="sd-date" libelle="À partir du" type="date" required value={f.date_effet} onChange={(e) => setF({ ...f, date_effet: e.target.value })} />
        <Bouton type="submit" variante="secondaire" className="sm:col-span-4">Enregistrer le solde de départ</Bouton>
      </form>
      <Message type={message.type}>{message.texte}</Message>
      <ul className="divide-y divide-slate-100 text-sm">
        {liste.map((sd) => (
          <li key={sd.id} className="flex justify-between py-2">
            <span>{sd.service_nom} · depuis le {formatDate(sd.date_effet)}</span>
            <span className="font-semibold tabular-nums">{formatMontant(sd.montant)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function Services() {
  const [services, setServices] = useState([])
  const [soldes, setSoldes] = useState([])
  const [pointsDeVente, setPointsDeVente] = useState([])
  const [edition, setEdition] = useState(null)
  const [baremeDe, setBaremeDe] = useState(null)
  const [mouvementDe, setMouvementDe] = useState(null)
  const [message, setMessage] = useState('')

  const charger = useCallback(async () => {
    const [s, so, p] = await Promise.all([api('/services/'), api('/services/soldes/'), api('/points-de-vente/')])
    setServices(s); setSoldes(so); setPointsDeVente(p)
    setBaremeDe((actuel) => (actuel ? s.find((x) => x.id === actuel.id) : null))
  }, [])
  useEffect(() => { Promise.resolve().then(charger) }, [charger])

  function fini(texte) {
    setEdition(null); setMouvementDe(null)
    if (texte) setMessage(texte)
    charger()
  }

  // Somme des soldes théoriques d'un service sur tous les points de vente.
  const soldeDe = (id) => soldes.reduce((t, p) => t + (p.services.find((x) => x.service === id)?.solde ?? 0), 0)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Services</h1>
        {!edition && <Bouton onClick={() => setEdition(SERVICE_VIDE)}>+ Ajouter un service</Bouton>}
      </div>
      <Message type="succes">{message}</Message>

      {edition && (
        <Carte titre={edition.id ? `Modifier ${edition.nom}` : 'Nouveau service'}>
          <FormulaireService initial={edition} onFini={fini} />
        </Carte>
      )}

      <div className="grid gap-3 sm:grid-cols-2">
        {soldes.map((p) => (
          <section key={p.point_de_vente} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:col-span-2">
            <p className="text-sm text-slate-600">Caisse théorique · {p.point_de_vente_nom}</p>
            <p className="text-2xl font-bold tabular-nums">{formatMontant(p.caisse)}</p>
          </section>
        ))}
        {services.map((s) => {
          const solde = soldeDe(s.id)
          const bas = s.seuil_alerte_solde > 0 && solde < s.seuil_alerte_solde
          return (
            <article key={s.id} className={`rounded-2xl border-l-8 bg-white p-4 shadow-sm ring-1 ring-slate-200 ${s.actif ? '' : 'opacity-60'}`}
              style={{ borderLeftColor: s.couleur }}>
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-semibold"><PastilleService nom={s.nom} couleur={s.couleur} /></h2>
                <span className={`rounded-full px-2 py-1 text-xs font-semibold ${s.actif ? 'bg-green-50 text-positif' : 'bg-slate-100 text-slate-600'}`}>
                  {s.actif ? '● Actif' : '○ Inactif'}
                </span>
              </div>
              <p className={`mt-2 text-xl font-bold tabular-nums ${solde < 0 || bas ? 'text-negatif' : ''}`}>
                {solde < 0 && '− '}{formatMontant(Math.abs(solde))}
              </p>
              {bas && <p className="text-sm font-semibold text-negatif">⚠ Sous le seuil d&apos;alerte ({formatMontant(s.seuil_alerte_solde)})</p>}
              <p className="text-xs text-slate-500">{s.baremes.length} tranche(s) de barème</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Bouton variante="secondaire" className="text-sm" onClick={() => setEdition(s)}>Modifier</Bouton>
                <Bouton variante="secondaire" className="text-sm" onClick={() => setBaremeDe(s)}>Barème</Bouton>
                <Bouton variante="secondaire" className="text-sm" onClick={() => setMouvementDe(s)}>Approvisionner</Bouton>
              </div>
            </article>
          )
        })}
      </div>

      <Carte titre="Soldes de départ">
        <SoldesDepart services={services} pointsDeVente={pointsDeVente} />
      </Carte>

      {baremeDe && (
        <Modale titre={`Barème de commission · ${baremeDe.nom}`} onFermer={() => setBaremeDe(null)}>
          <Bareme service={baremeDe} onChange={charger} />
          <Bouton variante="secondaire" className="mt-3 w-full" onClick={() => setBaremeDe(null)}>Fermer</Bouton>
        </Modale>
      )}
      {mouvementDe && (
        <Modale titre={`Solde ${mouvementDe.nom}`} onFermer={() => setMouvementDe(null)}>
          <MouvementService service={mouvementDe} pointsDeVente={pointsDeVente} onFini={fini} />
        </Modale>
      )}
    </div>
  )
}
