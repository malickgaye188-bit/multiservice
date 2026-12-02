# Clients, prêts et remboursements (étape 4)

## Principe

Un prêt fait **sortir** du cash de la caisse, sans être une dépense : l'argent
doit revenir. Un remboursement le fait **rentrer**. Les deux sont des opérations
du registre (types `PRET` et `REMBOURSEMENT`), rattachées à la session de caisse
de l'employé. Les tables `prets` et `remboursements` ajoutent le contexte : le
client, l'échéance, le prêt remboursé.

```mermaid
flowchart LR
    C[Client] -->|reçoit| P[Prêt<br/>opération PRET : caisse −]
    P -->|0..n| R[Remboursements<br/>opérations REMBOURSEMENT : caisse +]
```

## Calculs (jamais stockés)

| Valeur | Formule | Fonction |
|---|---|---|
| Reste dû d'un prêt | montant prêté − remboursements non annulés (0 si le prêt est annulé) | `credits.calculs.prets_avec_soldes` |
| Reste dû d'un client | somme des restes dus de ses prêts | `reste_du_client` |
| Total dû | somme sur tous les clients | `total_du` |
| Statut | ANNULE, SOLDE (reste 0), EN_RETARD (échéance dépassée), EN_COURS | `statut_pret` |

PostgreSQL calcule le reste dû de chaque prêt en une seule requête
(`SUM(...) FILTER (WHERE statut = 'VALIDEE')`).

## Règles

| Règle | Comportement |
|---|---|
| Montant ≤ 0 | refusé |
| Caisse non ouverte | refusé |
| Client d'un autre point de vente | refusé |
| Remboursement supérieur au reste dû | refusé, avec le reste dû dans le message |
| Prêt déjà soldé | refusé |
| Caisse qui deviendrait négative / client déjà débiteur | confirmation demandée |
| Double envoi | une seule opération (clé d'idempotence) |
| Deux remboursements simultanés | verrou sur le prêt : impossible de dépasser le reste dû |
| Annulation | admin ou gérant, motif obligatoire ; un prêt qui a des remboursements ne s'annule pas avant eux |

L'employé voit les prêts de **son point de vente** (pas seulement les siens) :
il doit pouvoir encaisser le remboursement d'un prêt accordé par un collègue.
Le cash entre alors dans **sa** caisse.

## Jeu de test de la section 11 : résultat

| Valeur | Attendu | Obtenu (test automatique et navigateur) |
|---|---|---|
| Caisse théorique | 124 800 F | 124 800 F |
| Solde Wave | 170 000 F | 170 000 F |
| Bénéfice | 800 F | 800 F |
| Reste dû par le client A | 6 000 F | 6 000 F |
