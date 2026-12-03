// Plan du site. Chaque espace est protégé par rôle (voir auth/Protege.jsx) ;
// le serveur vérifie de nouveau les droits sur chaque appel à l'API.
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { AuthProvider } from './auth/AuthContext'
import { accueilPour, useAuth } from './auth/contexte'
import Protege from './auth/Protege'
import Coquille from './composants/Coquille'
import AccesRefuse from './pages/AccesRefuse'
import Compte from './pages/Compte'
import Connexion from './pages/Connexion'
import Alertes from './pages/admin/Alertes'
import Bilans from './pages/admin/Bilans'
import Clients from './pages/admin/Clients'
import Controles from './pages/admin/Controles'
import Employes from './pages/admin/Employes'
import Journal from './pages/admin/Journal'
import Operations from './pages/admin/Operations'
import Services from './pages/admin/Services'
import TableauDeBord from './pages/admin/TableauDeBord'
import AccueilEmploye from './pages/employe/AccueilEmploye'
import Prets from './pages/employe/Prets'

function Racine() {
  const { utilisateur, chargement } = useAuth()
  if (chargement) return <p className="p-6 text-slate-500">Chargement…</p>
  return <Navigate to={utilisateur ? accueilPour(utilisateur) : '/connexion'} replace />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Racine />} />
          <Route path="/connexion" element={<Connexion />} />

          <Route element={<Protege />}>
            <Route path="/acces-refuse" element={<AccesRefuse />} />
            <Route element={<Coquille />}>
              <Route path="/compte" element={<Compte />} />

              <Route element={<Protege roles={['EMPLOYE']} />}>
                <Route path="/caisse" element={<AccueilEmploye />} />
                <Route path="/caisse/prets" element={<Prets />} />
              </Route>

              <Route element={<Protege roles={['ADMIN', 'GERANT']} />}>
                <Route path="/admin" element={<TableauDeBord />} />
                <Route path="/admin/employes" element={<Employes />} />
                <Route path="/admin/operations" element={<Operations />} />
                <Route path="/admin/clients" element={<Clients />} />
                <Route path="/admin/bilans" element={<Bilans />} />
                <Route path="/admin/controles" element={<Controles />} />
                <Route path="/admin/alertes" element={<Alertes />} />
              </Route>

              <Route element={<Protege roles={['ADMIN']} />}>
                <Route path="/admin/services" element={<Services />} />
                <Route path="/admin/journal" element={<Journal />} />
              </Route>
            </Route>
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
