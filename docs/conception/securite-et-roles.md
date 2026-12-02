# Authentification, rôles et sécurité (étape 2)

## Parcours de connexion

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant R as React
    participant D as API Django
    participant B as PostgreSQL
    R->>D: GET /api/auth/csrf/ (dépose le jeton anti-CSRF)
    U->>R: identifiant + mot de passe
    R->>D: POST /api/auth/connexion/
    D->>B: compte bloqué ? (échecs des 15 dernières minutes)
    D->>B: vérifie le mot de passe haché
    alt employé ou gérant
        D-->>R: connecté (cookie de session HttpOnly)
    else administrateur
        D-->>R: étape « code_2fa » (ou QR code la 1re fois)
        U->>R: code à 6 chiffres
        R->>D: POST /api/auth/verifier-code/
        D-->>R: connecté
    end
    D->>B: journal d'audit (CONNEXION / ECHEC_CONNEXION)
```

## Rôles et droits

| Action | Employé | Gérant | Admin |
|---|:---:|:---:|:---:|
| Se connecter, changer son mot de passe | ✔ | ✔ | ✔ |
| Espace caisse (`/caisse`) | ✔ | — | — |
| Tableau de bord (`/admin`) | — | ✔ (son point de vente) | ✔ |
| Voir les comptes du personnel | — | ✔ (son point de vente) | ✔ (tous) |
| Créer, modifier, désactiver un compte | — | — | ✔ |
| Réinitialiser la double authentification | — | — | ✔ |

Les droits sont vérifiés **côté serveur** sur chaque appel à l'API
(`apps/comptes/permissions.py`). Les gardes de React (`auth/Protege.jsx`)
servent seulement le confort d'affichage : un employé qui appelle directement
`/api/utilisateurs/` reçoit `403 Interdit`, ce que vérifient les tests.

## Mesures de sécurité

| Menace | Protection | Où |
|---|---|---|
| Vol de mots de passe dans la base | Hachage PBKDF2-SHA256 (Django), jamais en clair | `set_password` |
| Devinette de mot de passe | Blocage 15 min après 5 échecs ; message d'erreur identique pour tous | `views.minutes_de_blocage_restantes` |
| Mot de passe volé (admin) | Double authentification TOTP obligatoire, codes non réutilisables | `comptes/totp.py` |
| Poste laissé ouvert | Expiration après 30 min sans activité (serveur et navigateur) | `SESSION_*`, `AuthContext.jsx` |
| Vol de session par script (XSS) | Cookie de session `HttpOnly` ; React échappe tout le texte affiché | réglages |
| Requête forgée depuis un autre site (CSRF) | Jeton CSRF exigé sur toute écriture, connexion comprise | `csrf_protect` |
| Injection SQL | ORM Django : requêtes paramétrées | partout |
| Données invalides | Validation par sérialiseurs (téléphone +221, rôle/point de vente, robustesse du mot de passe) | `serializers.py` |
| Perte de traçabilité | Journal d'audit en ajout seul, protégé par un déclencheur SQL | `audit/` |
| Interface `/django-admin/` sans 2FA | Désactivée par défaut en production (`DJANGO_ADMIN_ACTIF`) | `config/urls.py` |
| Suppression d'un compte qui a un historique | Pas de suppression : désactivation seulement | `UtilisateurViewSet` |

## Pourquoi une session et pas un jeton JWT ?

Un jeton JWT gardé dans le navigateur (`localStorage`) peut être lu par n'importe
quel script de la page. Le cookie de session `HttpOnly`, lui, est invisible pour
JavaScript. La déconnexion est aussi immédiate : le serveur détruit la session,
alors qu'un JWT reste valable jusqu'à son expiration.

Condition : le front et l'API doivent paraître sur le même site. C'est le cas
en local (proxy de Vite) et en ligne grâce à une règle de réécriture de Render
(`/api/*` → service API), mise en place à l'étape 8.

## Limites connues

- Le secret TOTP est stocké en clair dans la base. Il ne sort jamais par l'API une
  fois la 2FA activée, mais un accès direct à la base le révélerait. Amélioration
  possible : le chiffrer avec une clé gardée dans les variables d'environnement.
- Le blocage se fait par identifiant. Un malveillant peut donc bloquer
  volontairement un employé pendant 15 minutes en tapant de faux mots de passe.
  C'est le compromis habituel, préférable à des essais illimités.
- Si l'unique administrateur perd son téléphone :
  `python manage.py reinitialiser_2fa admin` sur le serveur (action tracée).
