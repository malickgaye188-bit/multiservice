"""
API d'authentification et de gestion des comptes.

Parcours de connexion :

    Employé / gérant :  identifiant + mot de passe  ->  connecté
    Administrateur   :  identifiant + mot de passe  ->  code à 6 chiffres  ->  connecté
                        (1re fois : scanner le QR code, puis saisir un code)

On utilise la session Django (cookie HttpOnly, illisible par JavaScript)
plutôt qu'un jeton stocké dans le navigateur : un script malveillant injecté
dans la page ne pourrait pas voler la session.
"""

from datetime import datetime, timedelta
from io import BytesIO

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import adresse_ip, journaliser
from apps.referentiel.models import PointDeVente

from . import totp
from .models import TentativeConnexion, Utilisateur
from .permissions import EstAdmin, EstAdminOuGerant, EstConnecte, filtrer_par_point_de_vente
from .serializers import (
    ChangementMotDePasseSerializer,
    CodeSerializer,
    ConnexionSerializer,
    UtilisateurSerializer,
    instantane,
    profil,
)

CLE_2FA_UTILISATEUR = "2fa_utilisateur_id"
CLE_2FA_EXPIRATION = "2fa_expire_le"
DUREE_ETAPE_2FA = timedelta(minutes=5)


# ---------------------------------------------------------------------------
# Limitation des tentatives
# ---------------------------------------------------------------------------
def minutes_de_blocage_restantes(identifiant: str) -> int:
    """
    Nombre de minutes de blocage restantes pour cet identifiant (0 = pas bloqué).
    Bloqué si au moins CONNEXION_MAX_ECHECS échecs dans la fenêtre de
    CONNEXION_BLOCAGE_MINUTES, comptés depuis la dernière connexion réussie.
    """
    fenetre = timedelta(minutes=settings.CONNEXION_BLOCAGE_MINUTES)
    depuis = timezone.now() - fenetre
    derniere_reussite = (
        TentativeConnexion.objects.filter(identifiant__iexact=identifiant, reussie=True, cree_le__gte=depuis)
        .order_by("-cree_le")
        .values_list("cree_le", flat=True)
        .first()
    )
    echecs = TentativeConnexion.objects.filter(
        identifiant__iexact=identifiant, reussie=False, cree_le__gte=max(filter(None, [depuis, derniere_reussite]))
    ).order_by("-cree_le")
    if echecs.count() < settings.CONNEXION_MAX_ECHECS:
        return 0
    fin = echecs.first().cree_le + fenetre
    return max(1, int((fin - timezone.now()).total_seconds() // 60) + 1)


def enregistrer_tentative(request, identifiant: str, reussie: bool) -> None:
    TentativeConnexion.objects.create(identifiant=identifiant, adresse_ip=adresse_ip(request), reussie=reussie)


def reponse_bloquee(minutes: int) -> Response:
    return Response(
        {"detail": f"Trop de tentatives. Réessayez dans {minutes} minute(s)."},
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


def qr_svg(contenu: str) -> str:
    """QR code en SVG (texte), affiché directement par React."""
    image = qrcode.make(contenu, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    tampon = BytesIO()
    image.save(tampon)
    return tampon.getvalue().decode()


def finaliser_connexion(request, utilisateur: Utilisateur) -> Response:
    """Ouvre la session, trace la connexion et renvoie le profil."""
    request.session.pop(CLE_2FA_UTILISATEUR, None)
    request.session.pop(CLE_2FA_EXPIRATION, None)
    login(request, utilisateur, backend="django.contrib.auth.backends.ModelBackend")  # change la clé de session
    enregistrer_tentative(request, utilisateur.username, reussie=True)
    journaliser(request, "CONNEXION", "users", utilisateur.pk, utilisateur=utilisateur)
    return Response({"etape": "connecte", "utilisateur": profil(utilisateur)})


# ---------------------------------------------------------------------------
# Vues d'authentification
# ---------------------------------------------------------------------------
@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Dépose le cookie anti-CSRF que React renverra dans l'en-tête X-CSRFToken."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"detail": "ok"})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MoiView(APIView):
    """Qui est connecté ? (utilisateur = null si personne). Donne aussi le délai d'inactivité."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "utilisateur": profil(request.user) if request.user.is_authenticated else None,
                "inactivite_minutes": settings.DUREE_INACTIVITE_MINUTES,
            }
        )


@method_decorator(csrf_protect, name="dispatch")
class ConnexionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        donnees = ConnexionSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        identifiant = donnees.validated_data["identifiant"]

        if minutes := minutes_de_blocage_restantes(identifiant):
            return reponse_bloquee(minutes)

        utilisateur = authenticate(request, username=identifiant, password=donnees.validated_data["mot_de_passe"])
        if utilisateur is None:
            enregistrer_tentative(request, identifiant, reussie=False)
            journaliser(request, "ECHEC_CONNEXION", "users", nouvelle={"identifiant": identifiant})
            # Message volontairement vague : on ne révèle pas si l'identifiant existe.
            return Response({"detail": "Identifiant ou mot de passe incorrect."}, status=status.HTTP_400_BAD_REQUEST)

        if not (utilisateur.est_admin and settings.ADMIN_2FA_OBLIGATOIRE):
            return finaliser_connexion(request, utilisateur)

        # Administrateur : le mot de passe est bon, il reste le code à 6 chiffres.
        request.session[CLE_2FA_UTILISATEUR] = utilisateur.pk
        request.session[CLE_2FA_EXPIRATION] = (timezone.now() + DUREE_ETAPE_2FA).isoformat()
        if utilisateur.totp_active:
            return Response({"etape": "code_2fa"})

        # Première connexion : on génère le secret et on l'affiche UNE fois (QR code).
        if not utilisateur.totp_secret:
            utilisateur.totp_secret = totp.generer_secret()
            utilisateur.save(update_fields=["totp_secret"])
        uri = totp.uri_provisioning(utilisateur.totp_secret, utilisateur.username)
        return Response({"etape": "configurer_2fa", "secret": utilisateur.totp_secret, "qr_svg": qr_svg(uri)})


@method_decorator(csrf_protect, name="dispatch")
class VerificationCodeView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        pk = request.session.get(CLE_2FA_UTILISATEUR)
        expire = request.session.get(CLE_2FA_EXPIRATION)
        if not pk or not expire or timezone.now() > datetime.fromisoformat(expire):
            return Response({"detail": "Étape expirée. Recommencez la connexion."}, status=status.HTTP_400_BAD_REQUEST)
        utilisateur = Utilisateur.objects.get(pk=pk)
        if minutes := minutes_de_blocage_restantes(utilisateur.username):
            return reponse_bloquee(minutes)

        donnees = CodeSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        pas = totp.verifier(utilisateur.totp_secret, donnees.validated_data["code"], utilisateur.totp_dernier_pas)
        if pas is None:
            enregistrer_tentative(request, utilisateur.username, reussie=False)
            journaliser(request, "ECHEC_2FA", "users", utilisateur.pk, utilisateur=utilisateur)
            return Response({"detail": "Code incorrect ou déjà utilisé."}, status=status.HTTP_400_BAD_REQUEST)

        utilisateur.totp_dernier_pas = pas
        champs = ["totp_dernier_pas"]
        if not utilisateur.totp_active:
            utilisateur.totp_active = True
            champs.append("totp_active")
            journaliser(request, "ACTIVATION_2FA", "users", utilisateur.pk, utilisateur=utilisateur)
        utilisateur.save(update_fields=champs)
        return finaliser_connexion(request, utilisateur)


class DeconnexionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if request.user.is_authenticated:
            journaliser(request, "DECONNEXION", "users", request.user.pk)
        logout(request)  # vide et détruit la session côté serveur
        return Response({"detail": "Déconnecté."})


class MotDePasseView(APIView):
    """Chaque utilisateur peut changer son propre mot de passe."""

    permission_classes = [EstConnecte]

    def post(self, request):
        donnees = ChangementMotDePasseSerializer(data=request.data, context={"request": request})
        donnees.is_valid(raise_exception=True)
        if not request.user.check_password(donnees.validated_data["ancien"]):
            return Response({"ancien": ["Mot de passe actuel incorrect."]}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(donnees.validated_data["nouveau"])
        request.user.save()
        update_session_auth_hash(request, request.user)  # reste connecté après le changement
        journaliser(request, "CHANGEMENT_MOT_DE_PASSE", "users", request.user.pk)
        return Response({"detail": "Mot de passe modifié."})


# ---------------------------------------------------------------------------
# Gestion des comptes (administrateur ; lecture seule pour le gérant)
# ---------------------------------------------------------------------------
class UtilisateurViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Pas de suppression : un compte qui a saisi des opérations doit rester dans
    l'historique. On le DÉSACTIVE (is_active = false) : il ne peut plus se connecter.
    """

    serializer_class = UtilisateurSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [EstAdminOuGerant()]
        return [EstAdmin()]

    def get_queryset(self):
        qs = Utilisateur.objects.select_related("point_de_vente").order_by("role", "last_name", "first_name")
        return filtrer_par_point_de_vente(qs, self.request.user)

    def perform_create(self, serializer):
        utilisateur = serializer.save()
        journaliser(self.request, "CREATION", "users", utilisateur.pk, nouvelle=instantane(utilisateur))

    def perform_update(self, serializer):
        avant = instantane(serializer.instance)
        utilisateur = serializer.save()
        mot_de_passe_change = bool(serializer.validated_data.get("mot_de_passe"))
        apres = instantane(utilisateur) | ({"mot_de_passe": "réinitialisé"} if mot_de_passe_change else {})
        journaliser(self.request, "MODIFICATION", "users", utilisateur.pk, ancienne=avant, nouvelle=apres)

    @action(detail=True, methods=["post"], url_path="reinitialiser-2fa")
    def reinitialiser_2fa(self, request, pk=None):
        """Si un administrateur perd son téléphone : il devra rescanner un QR code."""
        utilisateur = self.get_object()
        utilisateur.totp_secret, utilisateur.totp_active, utilisateur.totp_dernier_pas = "", False, None
        utilisateur.save(update_fields=["totp_secret", "totp_active", "totp_dernier_pas"])
        journaliser(request, "REINITIALISATION_2FA", "users", utilisateur.pk)
        return Response({"detail": "Double authentification réinitialisée."})


class PointDeVenteListeView(APIView):
    """Liste des points de vente visibles (pour les formulaires et filtres)."""

    permission_classes = [EstConnecte]

    def get(self, request):
        qs = filtrer_par_point_de_vente(PointDeVente.objects.filter(actif=True), request.user, champ="pk")
        return Response([{"id": p.id, "nom": p.nom} for p in qs])
