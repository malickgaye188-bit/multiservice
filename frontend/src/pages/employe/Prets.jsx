// Espace employé : accorder un prêt, encaisser un remboursement (partiel ou total).
// Le cash du prêt sort de SA caisse ; celui du remboursement y entre.
import { useCallback, useEffect, useState } from 'react'
import { CartePret } from '../../composants/credits'
import { Bouton, Carte, Champ, ChampMontant, Message, Modale } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatMontant, formatTelephone } from '../../lib/format'

const premier = (v) => (Array.isArray(v) ? v[0] : v)

function NouveauPret({ onFini }) {
  const [recherche, setRecherche] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [client, setClient] = useState(null) // client existant choisi
  const [nouveau, setNouveau] = useState(null) // { nom, telephone } si nouveau client
  const [montant, setMontant] = useState('')
  const [echeance, setEcheance] = useState('')
  const [note, setNote] = useState('')
  const [cle, setCle] = useState(() => crypto.randomUUID())
  const [erreurs, setErreurs] = useState({})
  const [avertissements, setAvertissements] = useState(null)

  useEffect(() => {
    if (client || nouveau || recherche.trim().length < 2) return undefined
    const minuteur = setTimeout(() => {
      api(`/clients/?recherche=${encodeURIComponent(recherche.trim())}`).then(setSuggestions).catch(() => {})
    }, 250)
    return () => clearTimeout(minuteur)
  }, [recherche, client, nouveau])

  async function envoyer(confirme) {
    setErreurs({})
    try {
      const corps = { cle_idempotence: cle, montant: montant || 0, date_echeance: echeance || null, note, confirme }
      if (client) corps.client = client.id
      else corps.nouveau_client = nouveau
      const pret = await api('/prets/', { methode: 'POST', corps })
      setCle(crypto.randomUUID())
      onFini(`Prêt de ${formatMontant(pret.montant)} à ${pret.client_nom} enregistré.`)
    } catch (e) {
      if (e.statut === 409) setAvertissements(e.donnees.avertissements)
      else if (e.donnees?.detail || e.statut === 0) setErreurs({ detail: e.message })
      else setErreurs(e.donnees)
    }
  }

  return (
    <form onSubmit={(e) => { e.preventDefault(); envoyer(false) }} className="space-y-4">
      {client ? (
        <div className="flex items-center justify-between rounded-xl bg-slate-50 p-3">
          <span>
            <strong>{client.nom}</strong> {client.telephone && `· ${formatTelephone(client.telephone)}`}
            {client.reste_du > 0 && <span className="block text-sm text-negatif">Doit déjà {formatMontant(client.reste_du)}</span>}
          </span>
          <button type="button" className="text-sm underline" onClick={() => setClient(null)}>Changer</button>
        </div>
      ) : nouveau ? (
        <div className="space-y-3 rounded-xl border border-slate-200 p-3">
          <p className="text-sm font-semibold">Nouveau client</p>
          <Champ id="nc-nom" libelle="Nom du client" required value={nouveau.nom}
            onChange={(e) => setNouveau({ ...nouveau, nom: e.target.value })}
            erreur={premier(erreurs.nouveau_client?.nom)} />
          <Champ id="nc-tel" libelle="Téléphone (facultatif)" inputMode="tel" value={nouveau.telephone}
            onChange={(e) => setNouveau({ ...nouveau, telephone: e.target.value })}
            erreur={premier(erreurs.nouveau_client?.telephone)} />
          <button type="button" className="text-sm underline" onClick={() => setNouveau(null)}>Chercher un client existant</button>
        </div>
      ) : (
        <div>
          <Champ id="recherche-client" libelle="Client (nom ou téléphone)" value={recherche} autoComplete="off"
            onChange={(e) => setRecherche(e.target.value)} erreur={premier(erreurs.client)} />
          <ul className="mt-1 divide-y divide-slate-100 rounded-xl ring-1 ring-slate-200 empty:hidden">
            {recherche.trim().length >= 2 && suggestions.map((c) => (
              <li key={c.id}>
                <button type="button" className="w-full px-3 py-2 text-left hover:bg-slate-50"
                  onClick={() => { setClient(c); setSuggestions([]) }}>
                  {c.nom} {c.telephone && <span className="text-sm text-slate-500">· {formatTelephone(c.telephone)}</span>}
                  {c.reste_du > 0 && <span className="block text-xs text-negatif">Doit {formatMontant(c.reste_du)}</span>}
                </button>
              </li>
            ))}
          </ul>
          <button type="button" className="mt-2 text-sm font-semibold text-marque underline"
            onClick={() => setNouveau({ nom: recherche, telephone: '' })}>
            + Nouveau client
          </button>
        </div>
      )}

      <ChampMontant id="pret-montant" libelle="Montant prêté" valeur={montant} onChange={setMontant}
        erreur={premier(erreurs.montant)} />
      <Champ id="pret-echeance" libelle="À rembourser avant le (facultatif)" type="date" value={echeance}
        onChange={(e) => setEcheance(e.target.value)} erreur={premier(erreurs.date_echeance)} />
      <Champ id="pret-note" libelle="Note (facultatif)" maxLength={255} value={note} onChange={(e) => setNote(e.target.value)} />
      <Message type="erreur">{erreurs.detail}</Message>
      <Bouton type="submit" className="w-full">Enregistrer le prêt</Bouton>

      {avertissements && (
        <Modale titre="Vérifiez avant de confirmer" onFermer={() => setAvertissements(null)}>
          <ul className="mb-4 space-y-2">
            {avertissements.map((a) => <li key={a} className="rounded-lg bg-amber-50 p-3 text-amber-900">⚠ {a}</li>)}
          </ul>
          <div className="flex gap-2">
            <Bouton type="button" onClick={() => { setAvertissements(null); envoyer(true) }}>Confirmer le prêt</Bouton>
            <Bouton type="button" variante="secondaire" onClick={() => setAvertissements(null)}>Corriger</Bouton>
          </div>
        </Modale>
      )}
    </form>
  )
}

function Remboursement({ pret, onFini, onAnnuler }) {
  const [montant, setMontant] = useState(pret.reste)
  const [cle] = useState(() => crypto.randomUUID())
  const [erreur, setErreur] = useState('')
  async function envoyer(e) {
    e.preventDefault()
    try {
      const r = await api(`/prets/${pret.id}/rembourser/`, { methode: 'POST', corps: { cle_idempotence: cle, montant: montant || 0 } })
      onFini(`Remboursement de ${formatMontant(montant)} encaissé. Reste dû par ${r.client_nom} : ${formatMontant(r.reste)}.`)
    } catch (err) {
      setErreur(err.message)
    }
  }
  return (
    <Modale titre={`Remboursement · ${pret.client_nom}`} onFermer={onAnnuler}>
      <form onSubmit={envoyer} className="space-y-4">
        <p className="text-sm">Reste dû : <strong>{formatMontant(pret.reste)}</strong></p>
        <ChampMontant id="remb-montant" libelle="Montant reçu" valeur={montant} onChange={setMontant}
          aide="Remboursement partiel possible : modifiez le montant." />
        <Message type="erreur">{erreur}</Message>
        <div className="flex gap-2">
          <Bouton type="submit">Encaisser</Bouton>
          <Bouton type="button" variante="secondaire" onClick={onAnnuler}>Annuler</Bouton>
        </div>
      </form>
    </Modale>
  )
}

export default function Prets() {
  const [prets, setPrets] = useState([])
  const [filtre, setFiltre] = useState('')
  const [formulaire, setFormulaire] = useState(false)
  const [aRembourser, setARembourser] = useState(null)
  const [message, setMessage] = useState({ type: 'info', texte: '' })

  const charger = useCallback(async () => {
    try {
      setPrets(await api('/prets/?statut=OUVERT'))
    } catch (e) {
      setMessage({ type: 'erreur', texte: e.message })
    }
  }, [])
  useEffect(() => { Promise.resolve().then(charger) }, [charger])

  function fini(texte) {
    setFormulaire(false)
    setARembourser(null)
    setMessage({ type: 'succes', texte })
    charger()
  }

  const visibles = prets.filter((p) => {
    const f = filtre.trim().toLowerCase()
    return !f || p.client_nom.toLowerCase().includes(f) || p.client_telephone.includes(f)
  })

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Prêts aux clients</h1>
        {!formulaire && <Bouton onClick={() => setFormulaire(true)}>+ Nouveau prêt</Bouton>}
      </div>
      <Message type={message.type}>{message.texte}</Message>

      {formulaire && (
        <Carte titre="Nouveau prêt">
          <NouveauPret onFini={fini} />
          <Bouton variante="secondaire" className="mt-2 w-full" onClick={() => setFormulaire(false)}>Fermer</Bouton>
        </Carte>
      )}

      <Champ id="filtre" libelle="Rechercher un prêt en cours" type="search" value={filtre}
        onChange={(e) => setFiltre(e.target.value)} />
      {visibles.length === 0 && <p className="text-sm text-slate-500">Aucun prêt en cours.</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        {visibles.map((p) => (
          <CartePret key={p.id} pret={p}
            actions={<Bouton className="w-full" onClick={() => setARembourser(p)}>Encaisser un remboursement</Bouton>} />
        ))}
      </div>
      {aRembourser && <Remboursement pret={aRembourser} onFini={fini} onAnnuler={() => setARembourser(null)} />}
    </div>
  )
}
