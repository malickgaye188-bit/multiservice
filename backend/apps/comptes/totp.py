"""
Codes de double authentification à usage unique basés sur le temps (TOTP, RFC 6238).

C'est l'algorithme utilisé par Google Authenticator, Microsoft Authenticator,
FreeOTP… On l'écrit ici en quelques lignes (sans bibliothèque) pour pouvoir
l'expliquer :

  1. Le serveur et le téléphone partagent un secret (généré une fois, montré
     en QR code).
  2. Toutes les 30 secondes, chacun calcule HMAC-SHA1(secret, numéro_du_pas)
     et en tire un nombre à 6 chiffres.
  3. Si les deux nombres sont égaux, le téléphone est bien celui de l'admin.

Aucun réseau n'est nécessaire côté téléphone : seule l'heure doit être juste.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PAS_SECONDES = 30
CHIFFRES = 6


def generer_secret() -> str:
    """Secret aléatoire de 160 bits, encodé en base32 (format attendu par les applis)."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def pas_courant(instant: float | None = None) -> int:
    """Numéro du créneau de 30 secondes depuis le 1er janvier 1970."""
    return int((time.time() if instant is None else instant) // PAS_SECONDES)


def code_pour_pas(secret: str, pas: int) -> str:
    """Calcule le code à 6 chiffres d'un créneau donné (algorithme HOTP, RFC 4226)."""
    cle = base64.b32decode(secret)
    empreinte = hmac.new(cle, struct.pack(">Q", pas), hashlib.sha1).digest()
    decalage = empreinte[-1] & 0x0F
    nombre = struct.unpack(">I", empreinte[decalage : decalage + 4])[0] & 0x7FFFFFFF
    return str(nombre % 10**CHIFFRES).zfill(CHIFFRES)


def verifier(secret: str, code: str, dernier_pas: int | None, instant: float | None = None) -> int | None:
    """
    Vérifie un code. Accepte le créneau courant, le précédent et le suivant
    (tolérance de ±30 s pour une horloge de téléphone un peu décalée).
    Renvoie le pas accepté (à mémoriser pour empêcher la réutilisation), ou None.
    """
    code = (code or "").strip().replace(" ", "")
    if not (secret and code.isdigit() and len(code) == CHIFFRES):
        return None
    courant = pas_courant(instant)
    for pas in (courant - 1, courant, courant + 1):
        if dernier_pas is not None and pas <= dernier_pas:
            continue  # code déjà utilisé : on refuse le rejeu
        if hmac.compare_digest(code_pour_pas(secret, pas), code):
            return pas
    return None


def uri_provisioning(secret: str, compte: str, emetteur: str = "Multiservice") -> str:
    """Adresse otpauth:// encodée dans le QR code à scanner avec l'application."""
    return f"otpauth://totp/{quote(emetteur)}:{quote(compte)}?secret={secret}&issuer={quote(emetteur)}&digits={CHIFFRES}&period={PAS_SECONDES}"
