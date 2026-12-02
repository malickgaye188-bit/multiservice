// Écran de connexion en deux temps pour l'administrateur :
//   1) identifiant + mot de passe ;
//   2) code à 6 chiffres de l'application d'authentification
//      (la première fois : scanner le QR code affiché).
import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { accueilPour, useAuth } from '../auth/contexte'
import { Bouton, Champ, Message } from '../composants/ui'
import { api } from '../lib/api'

export default function Connexion() {
  const { utilisateur, setUtilisateur, messageSortie, setMessageSortie } = useAuth()
  const naviguer = useNavigate()
  const [etape, setEtape] = useState('identifiants') // identifiants | code_2fa | configurer_2fa
  const [identifiant, setIdentifiant] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [code, setCode] = useState('')
  const [config2fa, setConfig2fa] = useState(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  if (utilisateur) return <Navigate to={accueilPour(utilisateur)} replace />

  function terminer(reponse) {
    setMessageSortie('')
    setUtilisateur(reponse.utilisateur)
    naviguer(accueilPour(reponse.utilisateur), { replace: true })
  }

  async function soumettre(evenement) {
    evenement.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      if (etape === 'identifiants') {
        const r = await api('/auth/connexion/', {
          methode: 'POST',
          corps: { identifiant, mot_de_passe: motDePasse },
        })
        if (r.etape === 'connecte') return terminer(r)
        setMotDePasse('') // on n'en garde aucune trace
        setConfig2fa(r.etape === 'configurer_2fa' ? r : null)
        setEtape(r.etape)
      } else {
        terminer(await api('/auth/verifier-code/', { methode: 'POST', corps: { code } }))
      }
    } catch (e) {
      setErreur(e.message)
      if (e.message.includes('Recommencez')) setEtape('identifiants')
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex size-14 items-center justify-center rounded-2xl bg-marque text-2xl font-bold text-white">
            M
          </div>
          <h1 className="text-2xl font-bold">Multiservice</h1>
          <p className="text-slate-600">Dépôts, retraits et bilans</p>
        </div>

        <form onSubmit={soumettre} className="space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
          <Message type="info">{messageSortie}</Message>
          <Message type="erreur">{erreur}</Message>

          {etape === 'identifiants' && (
            <>
              <Champ id="identifiant" libelle="Identifiant" autoComplete="username" autoCapitalize="none"
                required value={identifiant} onChange={(e) => setIdentifiant(e.target.value)} />
              <Champ id="mdp" libelle="Mot de passe" type="password" autoComplete="current-password"
                required value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)} />
            </>
          )}

          {etape === 'configurer_2fa' && config2fa && (
            <div className="space-y-3 text-sm">
              <p className="font-semibold">Activez la double authentification</p>
              <ol className="list-decimal space-y-1 pl-5 text-slate-700">
                <li>Installez « Google Authenticator » ou « Microsoft Authenticator » sur votre téléphone.</li>
                <li>Scannez ce QR code avec l&apos;application.</li>
                <li>Saisissez le code à 6 chiffres affiché.</li>
              </ol>
              {/* SVG généré par notre serveur (pas de contenu externe). */}
              <div className="mx-auto w-48 [&_svg]:h-auto [&_svg]:w-full"
                dangerouslySetInnerHTML={{ __html: config2fa.qr_svg }} />
              <p className="break-all text-center text-xs text-slate-500">
                Clé manuelle : <code>{config2fa.secret}</code>
              </p>
            </div>
          )}

          {etape !== 'identifiants' && (
            <Champ id="code" libelle="Code à 6 chiffres" inputMode="numeric" autoComplete="one-time-code"
              pattern="[0-9 ]{6,7}" maxLength={7} required autoFocus value={code}
              onChange={(e) => setCode(e.target.value)} />
          )}

          <Bouton type="submit" className="w-full" disabled={envoi}>
            {envoi ? 'Vérification…' : etape === 'identifiants' ? 'Se connecter' : 'Valider le code'}
          </Bouton>
          {etape !== 'identifiants' && (
            <button type="button" className="w-full text-sm text-slate-600 underline"
              onClick={() => { setEtape('identifiants'); setCode(''); setErreur('') }}>
              Revenir
            </button>
          )}
        </form>
      </div>
    </main>
  )
}
