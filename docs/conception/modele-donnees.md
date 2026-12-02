# Modèle de données

Base : PostgreSQL 16 (Supabase en ligne). Les 15 tables demandées par le cahier
des charges existent avec ces noms exacts. Les tables techniques de Django
(sessions de connexion, permissions, migrations) s'ajoutent à ces 15 tables.

## Diagramme entité-association

```mermaid
erDiagram
    points_de_vente ||--o{ users : "emploie"
    points_de_vente ||--o{ soldes_depart : "a"
    services        ||--o{ soldes_depart : "a (vide = caisse)"
    services        ||--o{ baremes_commission : "a"
    services        ||--o{ connexions_services : "a"
    points_de_vente ||--o{ connexions_services : "a"
    users           ||--o{ sessions_caisse : "ouvre"
    points_de_vente ||--o{ sessions_caisse : "a"
    sessions_caisse ||--o{ operations : "contient"
    users           ||--o{ operations : "saisit / annule"
    services        |o--o{ operations : "concerne"
    points_de_vente ||--o{ operations : "a"
    points_de_vente ||--o{ clients : "a"
    clients         ||--o{ prets : "reçoit"
    operations      ||--o| prets : "sortie de cash (type PRET)"
    prets           ||--o{ remboursements : "est remboursé par"
    operations      ||--o| remboursements : "entrée de cash (type REMBOURSEMENT)"
    sessions_caisse ||--o{ controles : "est contrôlée par"
    services        |o--o{ controles : "vide = cash"
    points_de_vente ||--o{ clotures : "a"
    points_de_vente ||--o{ alertes : "reçoit"
    users           |o--o{ journal_audit : "auteur"

    operations {
        bigint id PK
        uuid cle_idempotence UK
        bigint point_de_vente_id FK
        bigint session_caisse_id FK "nullable"
        bigint employe_id FK
        bigint service_id FK "nullable"
        varchar type "DEPOT RETRAIT APPRO RAPATRIEMENT PRET REMBOURSEMENT"
        bigint montant "> 0"
        bigint commission ">= 0"
        varchar reference
        varchar telephone_client
        timestamptz date_operation
        varchar statut "VALIDEE ANNULEE"
        bigint annulee_par FK
        timestamptz annulee_le
        text motif_annulation
    }
```

## Tables, clés et contraintes

Tous les montants sont en `bigint` positif (francs CFA entiers). Toutes les clés
primaires sont des `bigint` auto-incrémentés. Les clés étrangères utilisent
`ON DELETE PROTECT` (on ne supprime pas une donnée dont dépend un historique),
sauf barèmes et connexions qui suivent leur service.

| Table | Rôle | Contraintes et index principaux |
|---|---|---|
| `users` | comptes (admin, gérant, employé) | `username` unique ; employé/gérant ⇒ point de vente obligatoire |
| `points_de_vente` | boutiques | `nom` unique |
| `services` | Wave, Orange Money… | `nom`, `code` uniques ; couleur `#RRGGBB` |
| `soldes_depart` | caisse et soldes initiaux | unique (pdv, service, date) et unique (pdv, date) pour la caisse |
| `baremes_commission` | grille de commission proposée | `montant_max ≥ montant_min` ; index (service, type, actif) |
| `sessions_caisse` | ouverture/clôture d'un employé | 1 seule session OUVERTE par employé ; fermée ⇔ date de fermeture |
| `operations` | **registre**, source de vérité | voir ci-dessous |
| `clients` | clients emprunteurs | téléphone unique par point de vente |
| `prets` | contexte d'un prêt | 1 opération PRET ↔ 1 prêt |
| `remboursements` | contexte d'un remboursement | 1 opération REMBOURSEMENT ↔ 1 remboursement |
| `controles` | montants réels constatés | 1 contrôle cash + 1 par service et par session |
| `clotures` | verrouillage jour/mois/année | 1 clôture active par période ; réouverture motivée |
| `alertes` | alertes automatiques | index (pdv, traitée, date) |
| `journal_audit` | traçabilité | **ajout seul** (déclencheur SQL) |
| `connexions_services` | futur import CSV / API | 1 par (service, pdv) ; aucun secret stocké |

### Contraintes du registre `operations`

- `montant > 0` ; `commission ≥ 0`.
- `cle_idempotence` unique : un double envoi ne crée qu'une opération.
- Un service est obligatoire pour DEPOT, RETRAIT, APPRO, RAPATRIEMENT, et interdit pour PRET et REMBOURSEMENT.
- La commission n'est permise que sur DEPOT et RETRAIT.
- Une session de caisse est obligatoire pour les opérations de guichet.
- Annulée ⇔ auteur + date + motif non vide.
- **Déclencheur `operations_ajout_seul`** : DELETE interdit ; UPDATE interdit sauf
  le passage VALIDEE → ANNULEE ; une opération annulée est figée.
- Index : (pdv, date), (employé, date), (service, date), (statut, date), (référence).

## Effet de chaque type d'opération

| Type | Caisse (cash) | Solde du service |
|---|---|---|
| Dépôt | + montant + commission | − montant |
| Retrait | − montant + commission | + montant |
| Approvisionnement | 0 | + montant |
| Rapatriement | 0 | − montant |
| Prêt | − montant | 0 |
| Remboursement | + montant | 0 |

Une opération annulée a un effet nul.

## Choix de conception justifiés

- **Prêts dans le registre** : un prêt et un remboursement sont aussi des opérations
  (types PRET, REMBOURSEMENT). La caisse se calcule ainsi à partir d'une seule
  table. Les tables `prets` et `remboursements` ajoutent le client et l'échéance.
- **Rien de calculé n'est stocké** : pas de colonne « solde » ni « reste dû ».
  `controles` ne garde que le montant réel ; l'écart se recalcule.
- **Double protection** : règles dans le code Python et dans PostgreSQL, pour qu'une
  requête SQL directe (console Supabase) ne puisse pas falsifier l'historique.
- **Rôle par champ** plutôt que par groupes : trois profils fixes, plus simple à tester.

## Limites connues (étape 1)

- Approvisionnement et rapatriement ne touchent pas la caisse, comme dans la
  formule du cahier des charges. Si l'approvisionnement est payé en cash depuis
  la caisse, il faudra le préciser (question ouverte).
- Les barèmes de commission chargés sont fictifs.
- Les dépenses de la boutique ne sont pas encore gérées.
