# Saisie des opérations et moteur de calcul (étape 3)

## Parcours d'une opération

```mermaid
flowchart TD
    A[L'employé fait l'opération sur le terminal de l'opérateur] --> B[Il la saisit : service, type, montant, commission, référence]
    B --> C{Clé d'idempotence déjà connue ?}
    C -- oui --> D[Renvoie l'opération existante : pas de doublon]
    C -- non --> E{Contrôles bloquants}
    E -- montant ≤ 0, service inactif, caisse fermée, période clôturée --> F[Refus 400 avec message]
    E -- OK --> G{Avertissements ?}
    G -- montant > seuil, solde ou caisse deviendrait négatif --> H[409 : l'employé confirme ou corrige]
    H -- confirme --> I
    G -- non --> I[Enregistrement + journal d'audit, dans une transaction]
```

## Formules (traduction directe de la section 6)

Chaque type d'opération porte un signe sur la caisse et sur le service
(`EFFETS` dans `apps/caisse/models.py`). PostgreSQL fait la somme pondérée en
une seule requête :

```sql
SUM(CASE type WHEN 'DEPOT' THEN montant WHEN 'RETRAIT' THEN -montant ... END + commission)
```

| Calcul | Fonction | Formule |
|---|---|---|
| Solde théorique d'un service | `calculs.solde_service` | départ + retraits − dépôts + approvisionnements − rapatriements |
| Caisse théorique du point de vente | `calculs.caisse_point_de_vente` | départ + dépôts − retraits + commissions − prêts + remboursements − approvisionnements + rapatriements |
| Caisse théorique d'un employé | `calculs.caisse_session` | cash déclaré à l'ouverture + effets de ses opérations |
| Totaux par service | `calculs.totaux_par_service` | nombre, dépôts, retraits, commissions |

Les opérations annulées sont exclues de toutes les sommes (`statut = VALIDEE`).
Le solde de départ retenu est le plus récent à la date du calcul ; seules les
opérations à partir de sa date d'effet s'y ajoutent.

## Contrôles

| Contrôle | Type | Où |
|---|---|---|
| Montant entier > 0, ≤ 100 000 000 F | bloquant | sérialiseur + contrainte SQL |
| Commission ≤ montant | bloquant | sérialiseur |
| Service actif | bloquant | `services.enregistrer_operation` |
| Caisse ouverte (dépôt / retrait) | bloquant | idem |
| Période non clôturée | bloquant | `controle.services.verifier_periode_ouverte` |
| Approvisionnement / rapatriement réservés à l'admin | bloquant | idem |
| Montant au-dessus du seuil du service | confirmation | idem |
| Solde du service ou caisse qui deviendrait négatif | confirmation | idem |
| Double envoi (même clé) | sans effet : renvoie l'existante | idem + contrainte unique |

## Annulation

Réservée à l'administrateur et au gérant (sur son point de vente). Le motif est
obligatoire (5 caractères minimum). L'opération reste visible, ses effets
passent à 0, l'ancienne et la nouvelle valeur sont journalisées. Une opération
déjà annulée, ou située dans une période clôturée, ne peut pas l'être.

## Décision : l'approvisionnement est payé par la caisse

Le cahier des charges ne faisait pas bouger la caisse lors d'un approvisionnement.
Le propriétaire a confirmé que la boutique recharge ses services avec le cash
du tiroir : l'approvisionnement fait donc baisser la caisse, et le rapatriement
(argent du service rendu en cash) la fait remonter. Un avertissement s'affiche
si la caisse du point de vente deviendrait négative.
