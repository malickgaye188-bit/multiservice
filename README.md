# Multiservice : dépôts, retraits et bilans (Sénégal)

Plateforme de gestion qui réunit sur un seul écran tous les services de
transfert d'argent (Wave, Orange Money, Free Money, Wizall, Kapay, Western Union,
Ria, Baobab, Ecobank, Canal Plus…). Elle enregistre les dépôts, retraits, prêts
et remboursements, et calcule automatiquement les bilans.

> **Ce n'est pas un opérateur de paiement.** L'employé fait l'opération sur le
> terminal de l'opérateur, puis l'enregistre ici. La plateforme ne déplace
> aucun argent et n'appelle aucune API d'opérateur.

## Pile technique

| Partie | Technologie | Hébergement prévu |
|---|---|---|
| Interface | React 19 + Vite + Tailwind CSS | Render (site statique) |
| API | Python 3.12+ / Django 5.2 LTS + Django REST Framework | Render (service web) |
| Base de données | PostgreSQL 16 | Supabase |

## Arborescence

```
multiservice/
├── backend/                 API Django
│   ├── config/              réglages, routes
│   ├── apps/
│   │   ├── comptes/         utilisateurs et rôles
│   │   ├── referentiel/     points de vente, services, barèmes, soldes de départ
│   │   ├── caisse/          sessions de caisse, registre des opérations
│   │   ├── credits/         clients, prêts, remboursements
│   │   ├── controle/        contrôles de caisse, clôtures, alertes
│   │   ├── audit/           journal d'audit
│   │   └── bilans/          bilans automatiques, exports PDF/Excel (aucune table)
│   └── tests/               tests automatiques (pytest)
├── frontend/                application React
└── docs/                    dossier de conception, captures
```

## Lancer le projet en local

Prérequis : Python 3.12 ou plus, Node.js 20 ou plus, PostgreSQL 16.

### 1. Base de données

```bash
sudo -u postgres psql -c "CREATE ROLE multiservice LOGIN PASSWORD 'multiservice' CREATEDB;"
```

```bash
sudo -u postgres psql -c "CREATE DATABASE multiservice OWNER multiservice;"
```

(Sous Windows, faites la même chose avec pgAdmin.)

### 2. API Django

```bash
cd backend
```

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate      # Windows : .venv\Scripts\activate
```

```bash
pip install -r requirements-dev.txt
```

```bash
cp .env.example .env           # Windows : copy .env.example .env
```

```bash
python manage.py migrate
```

```bash
python manage.py donnees_exemple
```

```bash
python manage.py runserver
```

Vérification : http://localhost:8000/api/sante/ doit répondre `{"statut": "ok", ...}`.

Comptes de démonstration (mot de passe `Demo-Senegal-2026`) :

| Identifiant | Rôle |
|---|---|
| `admin` | Administrateur : à la 1re connexion, scannez le QR code avec Google Authenticator |
| `gerant` | Gérant de la Boutique principale |
| `awa`, `moussa` | Employés (caissiers) |

Interface d'administration de secours (local uniquement) : http://localhost:8000/django-admin/

Administrateur qui a perdu son téléphone :

```bash
python manage.py reinitialiser_2fa admin
```

### 3. Application React

Dans un second terminal :

```bash
cd frontend
```

```bash
npm install
```

```bash
npm run dev
```

Ouvrez http://localhost:5173 et connectez-vous avec un compte de démonstration.

## Tests et qualité

```bash
cd backend && .venv/bin/pytest
```

```bash
cd backend && .venv/bin/ruff check .
```

## Règles d'or (résumé)

1. Les bilans ne sont jamais saisis ni stockés : ils sont recalculés à partir des opérations.
2. Une opération ne se supprime ni ne se modifie : elle s'annule avec un motif.
   La base PostgreSQL elle-même l'interdit (déclencheur SQL).
3. Tous les montants sont des entiers en francs CFA.
4. Aucun code PIN client ni identifiant d'opérateur n'est stocké.

Le détail se trouve dans :
- [docs/conception/modele-donnees.md](docs/conception/modele-donnees.md)
- [docs/conception/securite-et-roles.md](docs/conception/securite-et-roles.md)
- [docs/conception/operations-et-calculs.md](docs/conception/operations-et-calculs.md)
- [docs/conception/credits-clients.md](docs/conception/credits-clients.md)
- [docs/conception/bilans-et-clotures.md](docs/conception/bilans-et-clotures.md)
- [docs/conception/tableau-de-bord-alertes-audit.md](docs/conception/tableau-de-bord-alertes-audit.md)
