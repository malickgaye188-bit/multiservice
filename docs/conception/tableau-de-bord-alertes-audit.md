# Tableau de bord en direct, alertes et journal d'audit (étape 6)

## 1. Tableau de bord en direct

`GET /api/tableau-de-bord/[?point_de_vente=]` (administrateur ; le gérant est limité à son point de vente).

Contenu, **recalculé à chaque appel** à partir du registre :
- bénéfice, volume et nombre d'opérations du jour ;
- comparaison avec **hier à la même heure** (pas avec la journée d'hier entière,
  qui serait forcément plus grosse le matin) ;
- caisse (cash) théorique et solde de chaque service, avec un état `OK`, `BAS`
  (sous le seuil d'alerte du service) ou `NEGATIF` ;
- caisses ouvertes : employé, heure d'ouverture, caisse théorique, commissions ;
- bénéfice du jour par employé, 10 dernières opérations ;
- alertes à traiter, total dû par les clients et prêts en retard.

**« En direct » = rafraîchissement automatique.** React redemande la situation
toutes les 15 s (variable `TABLEAU_DE_BORD_RAFRAICHISSEMENT_SECONDES`), seulement
quand l'onglet est visible, et tout de suite quand on y revient. On n'utilise pas
de WebSocket : c'est plus simple, sans serveur supplémentaire, et 15 s suffisent
pour suivre une boutique. Limite : ce n'est pas instantané.

## 2. Alertes automatiques

Une alerte est un signal enregistré (table `alertes`), avec qui l'a traitée et quand.

| Type | Déclenchement | Niveau |
|---|---|---|
| Écart de caisse | clôture d'une caisse avec un écart ≠ 0 | Critique s'il manque de l'argent, sinon Attention |
| Montant inhabituel | opération confirmée au-dessus du seuil de confirmation du service | Attention |
| Solde bas | solde théorique d'un service passé sous son seuil d'alerte (seuil 0 = jamais) | Critique si négatif, sinon Attention |
| Annulations répétées | N opérations d'un même employé annulées le même jour (N = `ALERTE_ANNULATIONS_MAX`, 3 par défaut) | Attention |
| Prêt en retard | prêt non soldé dont l'échéance est dépassée | Attention |

Anti-doublons : pas de nouvelle alerte « solde bas » ou « annulations répétées »
tant que la précédente n'est pas traitée ; une seule alerte par prêt en retard.

Les prêts en retard sont vérifiés à l'ouverture du tableau de bord et de la liste
des alertes, et par la commande `python manage.py verifier_alertes`
(à planifier chaque matin en production, étape 8).

API : `GET /api/alertes/?statut=a_traiter|traitees|toutes&type=&niveau=`,
`GET /api/alertes/compteur/`, `POST /api/alertes/{id}/traiter/` (commentaire facultatif,
inscrit au journal d'audit). Le nombre d'alertes à traiter s'affiche dans le menu
(rouge s'il y en a une critique).

## 3. Journal d'audit

`GET /api/journal/` (administrateur seulement), filtres : utilisateur, action, type d'objet,
identifiant, dates. Lecture seule : l'API n'offre ni création ni suppression, et la base
refuse toute modification (déclencheur PostgreSQL, étape 1).

Actions journalisées : connexions et échecs, double authentification, mots de passe,
création / modification de paramètres, opérations, annulations, prêts, remboursements,
ouverture et clôture de caisse, clôture et réouverture de période, exports, traitement d'alerte.
Chaque ligne garde l'ancienne et la nouvelle valeur, l'utilisateur, la date et l'adresse IP.

Tests : `backend/tests/test_etape6_tableau_alertes.py` ; captures : `docs/captures/etape6-*`.
