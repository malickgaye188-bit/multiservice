// Formulaire de saisie d'une opération, pensé pour < 10 secondes au téléphone :
//   1. toucher le service (gros boutons colorés)   2. Dépôt ou Retrait
//   3. taper le montant (commission proposée)       4. « Enregistrer l'opération »
//
// Anti double envoi : une clé unique (UUID) est créée pour chaque opération
// AVANT l'envoi. Si le réseau coupe et qu'on ré-appuie, la même clé est
// renvoyée et le serveur ne crée pas de doublon. Nouvelle clé après succès.
import { useEffect, useState } from 'react'
import { Bouton, ChampMontant, Champ, Message, Modale } from '../../composants/ui'
import { api } from '../../lib/api'
import { formatMontant } from '../../lib/format'

const nouvelleCle = () => crypto.randomUUID()

export default function SaisieOperation({ services, onEnregistree }) {
  const [service, setService] = useState(null)
  const [type, setType] = useState('DEPOT')
  const [montant, setMontant] = useState('')
  const [commission, setCommission] = useState('')
  const [commissionProposee, setCommissionProposee] = useState(null)
  const [telephone, setTelephone] = useState('')
  const [reference, setReference] = useState('')
  const [cle, setCle] = useState(nouvelleCle)
  const [erreurs, setErreurs] = useState({})
  const [message, setMessage] = useState({ type: 'info', texte: '' })
  const [avertissements, setAvertissements] = useState(null)
  const [envoi, setEnvoi] = useState(false)

  // Commission proposée par le barème quand le service, le type ou le montant change.
  useEffect(() => {
    if (!service || !montant) return undefined
    const minuteur = setTimeout(() => {
      api(`/services/${service.id}/commission/?type=${type}&montant=${montant}`)
        .then((r) => {
          setCommissionProposee(r.commission)
          if (r.commission !== null) setCommission(r.commission)
        })
        .catch(() => setCommissionProposee(null))
    }, 300)
    return () => clearTimeout(minuteur)
  }, [service, type, montant])

  function reinitialiser() {
    setMontant(''); setCommission(''); setCommissionProposee(null)
    setTelephone(''); setReference(''); setErreurs({})
    setCle(nouvelleCle())
  }

  async function envoyer(confirme = false) {
    setEnvoi(true)
    setErreurs({})
    try {
      const op = await api('/operations/', {
        methode: 'POST',
        corps: {
          cle_idempotence: cle, service: service.id, type, montant: montant === '' ? 0 : montant,
          commission: commission === '' ? 0 : commission, telephone_client: telephone, reference, confirme,
        },
      })
      setAvertissements(null)
      setMessage({
        type: 'succes',
        texte: `${op.doublon ? 'Déjà enregistrée' : 'Enregistrée'} : ${op.type_libelle} ${op.service_nom} ${formatMontant(op.montant)} (n° ${op.id})`,
      })
      reinitialiser()
      onEnregistree()
    } catch (e) {
      if (e.statut === 409 && e.donnees.confirmation_requise) {
        setAvertissements(e.donnees.avertissements)
      } else if (e.statut === 400 && !e.donnees.detail) {
        setErreurs(e.donnees)
        setMessage({ type: 'erreur', texte: 'Corrigez les champs signalés.' })
      } else {
        // Réseau coupé ou autre : on GARDE la clé pour qu'un nouvel essai ne crée pas de doublon.
        setMessage({ type: 'erreur', texte: e.message })
      }
    } finally {
      setEnvoi(false)
    }
  }

  function soumettre(e) {
    e.preventDefault()
    if (!service) return setMessage({ type: 'erreur', texte: 'Choisissez un service.' })
    if (!montant) return setErreurs({ montant: ['Le montant doit être supérieur à 0.'] })
    envoyer(false)
  }

  const premier = (v) => (Array.isArray(v) ? v[0] : v)

  return (
    <form onSubmit={soumettre} className="space-y-4">
      <fieldset>
        <legend className="mb-2 text-sm font-medium text-slate-700">1. Service</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {services.map((s) => {
            const choisi = service?.id === s.id
            return (
              <button key={s.id} type="button" aria-pressed={choisi}
                onClick={() => { setService(s); setMessage({ type: 'info', texte: '' }) }}
                className={`flex min-h-14 items-center gap-2 rounded-xl border-2 px-3 text-left font-semibold transition ${choisi ? 'text-white' : 'bg-white text-slate-800'}`}
                style={{ borderColor: s.couleur, backgroundColor: choisi ? s.couleur : undefined }}>
                <span aria-hidden="true" className="size-3 shrink-0 rounded-full ring-2 ring-white"
                  style={{ backgroundColor: s.couleur }} />
                <span className="truncate">{s.nom}</span>
                {choisi && <span className="ml-auto" aria-hidden="true">✔</span>}
              </button>
            )
          })}
        </div>
      </fieldset>

      <fieldset>
        <legend className="mb-2 text-sm font-medium text-slate-700">2. Type</legend>
        <div className="grid grid-cols-2 gap-2">
          {[
            ['DEPOT', 'Dépôt', 'le client donne du cash'],
            ['RETRAIT', 'Retrait', 'le client reçoit du cash'],
          ].map(([valeur, libelle, aide]) => (
            <button key={valeur} type="button" aria-pressed={type === valeur} onClick={() => setType(valeur)}
              className={`min-h-14 rounded-xl border-2 px-3 py-2 ${type === valeur ? 'border-marque bg-marque text-white' : 'border-slate-300 bg-white'}`}>
              <span className="block font-bold">{libelle}</span>
              <span className="block text-xs opacity-80">{aide}</span>
            </button>
          ))}
        </div>
      </fieldset>

      <div className="grid gap-3 sm:grid-cols-2">
        <ChampMontant id="montant" libelle="3. Montant" valeur={montant} onChange={setMontant}
          erreur={premier(erreurs.montant)} />
        <ChampMontant id="commission" libelle="Commission" valeur={commission} onChange={setCommission}
          erreur={premier(erreurs.commission)}
          aide={commissionProposee !== null ? `Proposée par le barème : ${formatMontant(commissionProposee)}` : 'Pas de barème : saisissez-la.'} />
        <Champ id="reference" libelle="Référence de la transaction" value={reference} maxLength={60}
          onChange={(e) => setReference(e.target.value)} erreur={premier(erreurs.reference)} />
        <Champ id="telephone" libelle="N° du client (facultatif)" inputMode="tel" placeholder="77 123 45 67"
          value={telephone} onChange={(e) => setTelephone(e.target.value)} erreur={premier(erreurs.telephone_client)} />
      </div>

      <Message type={message.type}>{message.texte}</Message>

      <Bouton type="submit" className="w-full text-lg" disabled={envoi}>
        {envoi ? 'Enregistrement…' : "Enregistrer l'opération"}
      </Bouton>

      {avertissements && (
        <Modale titre="Vérifiez avant de confirmer" onFermer={() => setAvertissements(null)}>
          <ul className="mb-3 space-y-2">
            {avertissements.map((a) => <li key={a} className="rounded-lg bg-amber-50 p-3 text-amber-900">⚠ {a}</li>)}
          </ul>
          <p className="mb-4 text-sm">
            {type === 'DEPOT' ? 'Dépôt' : 'Retrait'} {service?.nom} : <strong>{formatMontant(montant || 0)}</strong>
            {' '}(commission {formatMontant(commission || 0)})
          </p>
          <div className="flex gap-2">
            <Bouton type="button" onClick={() => envoyer(true)} disabled={envoi}>Confirmer</Bouton>
            <Bouton type="button" variante="secondaire" onClick={() => setAvertissements(null)}>Corriger</Bouton>
          </div>
        </Modale>
      )}
    </form>
  )
}
