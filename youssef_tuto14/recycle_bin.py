"""Corbeille Windows intégrée — stdlib + PowerShell uniquement.

Trois opérations, aucune suppression directe :

* ``list_items()``  : ``Shell.Application`` ``Namespace(10)`` (Corbeille) ;
* ``restore(index)`` : verbe Shell « restore » / « restaurer », avec vérification
  que l'élément a réellement quitté la Corbeille ;
* ``empty()``       : ``Clear-RecycleBin -Force``.

Les scripts PowerShell sont des constantes figées. Seul l'index de restauration
est substitué, après validation stricte d'un entier : aucune entrée utilisateur
n'est jamais concaténée dans une commande. Les en-têtes de colonnes sont lus à
l'exécution afin de fonctionner avec une Windows française ou anglaise.
"""

from __future__ import annotations

import json
import re
import subprocess

from .utils import log

LIST_TIMEOUT = 20
ACTION_TIMEOUT = 30
MAX_ITEMS = 1000
MAX_TEXT = 512

_LIST_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject Shell.Application
$bin = $shell.Namespace(10)
if ($null -eq $bin) { Write-Output '{"items":[],"headers":{},"available":false}'; exit }
$headers = @{}
for ($i = 0; $i -lt 48; $i++) { $headers[[string]$i] = [string]$bin.GetDetailsOf($null, $i) }
function Find-Column([string[]]$needles) {
  for ($i = 0; $i -lt 48; $i++) {
    $header = [string]$headers[[string]$i]
    foreach ($needle in $needles) {
      if ($header -and $header.IndexOf($needle, [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $i }
    }
  }
  return -1
}
# Windows FR utilise une apostrophe typographique (U+2019) dans cet en-tête :
# on cherche uniquement des fragments sans apostrophe, pour rester robuste
# quelle que soit la page de code du shell qui reçoit le script.
$colOriginal = Find-Column @('Original Location', 'Emplacement', 'Ubicacion')
$colDeleted = Find-Column @('Date deleted', 'Date de suppression', 'Date supprimée', 'Deleted date', 'Fecha de eliminación')
$colSize = Find-Column @('Size', 'Taille', 'Tamaño')
$collection = $bin.Items()
$items = @()
for ($i = 0; $i -lt $collection.Count; $i++) {
  $item = $collection.Item($i)
  $original = ''
  $deleted = ''
  $sizeText = ''
  if ($colOriginal -ge 0) { $original = [string]$bin.GetDetailsOf($item, $colOriginal) }
  if ($colDeleted -ge 0) { $deleted = [string]$bin.GetDetailsOf($item, $colDeleted) }
  if ($colSize -ge 0) { $sizeText = [string]$bin.GetDetailsOf($item, $colSize) }
  $sizeBytes = -1
  try {
    $entry = Get-Item -LiteralPath ([string]$item.Path) -Force -ErrorAction Stop
    if (-not $entry.PSIsContainer) { $sizeBytes = [int64]$entry.Length }
  } catch { $sizeBytes = -1 }
  $items += [pscustomobject]@{
    index = $i
    name = [string]$item.Name
    path = [string]$item.Path
    original = $original
    deleted = $deleted
    size_text = $sizeText
    size_bytes = $sizeBytes
  }
}
[pscustomobject]@{ items = @($items); headers = $headers; available = $true } |
  ConvertTo-Json -Depth 6 -Compress
"""

_RESTORE_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject Shell.Application
$bin = $shell.Namespace(10)
if ($null -eq $bin) { Write-Output 'NO_BIN'; exit }
$collection = $bin.Items()
$index = __TGC_INDEX__
if ($index -lt 0 -or $index -ge $collection.Count) { Write-Output 'NOT_FOUND'; exit }
$item = $collection.Item($index)
$name = [string]$item.Name
$before = $collection.Count
$used = ''
$verbs = @()
try { $verbs = @($item.Verbs()) } catch { $verbs = @() }
foreach ($verb in $verbs) {
  $label = [string]$verb.Name
  if ($label -match 'restaur|restor|tablir|restitu') {
    try {
      $verb.DoIt()
      $used = $label
      break
    } catch { $used = '' }
  }
}
if (-not $used) {
  foreach ($label in @('restore', 'Restaurer', 'Rétablir', 'Restore')) {
    try {
      $item.InvokeVerb($label)
      $used = $label
      break
    } catch { $used = '' }
  }
}
if (-not $used) { Write-Output 'NO_VERB'; exit }
for ($attempt = 0; $attempt -lt 4; $attempt++) {
  Start-Sleep -Milliseconds 250
  $after = $bin.Items().Count
  if ($after -lt $before) {
    Write-Output ('OK|' + $used + '|' + $name)
    exit
  }
}
Write-Output ('UNCONFIRMED|' + $used + '|' + $name)
"""

_EMPTY_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
try {
  $shell = New-Object -ComObject Shell.Application
  $bin = $shell.Namespace(10)
  $before = if ($null -eq $bin) { 0 } else { $bin.Items().Count }
  Clear-RecycleBin -Force -ErrorAction Stop
  $after = if ($null -eq $bin) { 0 } else { $bin.Items().Count }
  Write-Output ('OK|' + $before + '|' + $after)
} catch {
  Write-Output ('FAIL|' + ([string]$_.Exception.Message))
}
"""

_UNIT_FACTORS = {
    "o": 1, "octet": 1, "octets": 1, "b": 1, "byte": 1, "bytes": 1,
    "ko": 1024, "kib": 1024, "kb": 1024,
    "mo": 1024 ** 2, "mib": 1024 ** 2, "mb": 1024 ** 2,
    "go": 1024 ** 3, "gib": 1024 ** 3, "gb": 1024 ** 3,
    "to": 1024 ** 4, "tib": 1024 ** 4, "tb": 1024 ** 4,
}
_SIZE_RE = re.compile(r"^\s*([\d\s\u00a0.,]+)\s*([A-Za-z]+)\s*$")


def _run(script: str, timeout: int) -> tuple[bool, str]:
    """Exécute un script PowerShell figé, sans fenêtre console, avec timeout."""
    command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:
        return False, str(exc)
    output = (completed.stdout or completed.stderr or "").strip()
    if completed.returncode != 0:
        return False, output[:MAX_TEXT]
    return True, output


def _safe_text(value, limit: int = MAX_TEXT) -> str:
    """Normalise un texte affichable sans jamais faire confiance à sa source."""
    text = str(value if value is not None else "")[:limit]
    # Les HEURES FR de la Corbeille contiennent des marques de direction (U+200E
    # etc.) invisibles : on les retire pour un affichage lisible, sans rien inventer.
    marks = "\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e"
    return "".join(
        char for char in text
        if char not in marks and (char in ("\n", "\t") or ord(char) >= 32)
    )


def parse_size_text(text: str) -> int | None:
    """Convertit une taille localisée (FR/EN) en octets ; None si illisible."""
    match = _SIZE_RE.fullmatch(_safe_text(text, 64))
    if not match:
        return None
    number = match.group(1).replace("\u00a0", "").replace(" ", "")
    if "," in number and "." in number:
        number = number.replace(".", "")
    number = number.replace(",", ".")
    try:
        value = float(number)
    except ValueError:
        return None
    factor = _UNIT_FACTORS.get(match.group(2).lower())
    if factor is None or value < 0:
        return None
    return int(round(value * factor))


def list_items() -> tuple[list[dict], str]:
    """Retourne ``(éléments réels, erreur)`` de la Corbeille.

    Chaque élément contient ``index``, ``name``, ``path`` (chemin dans la
    Corbeille), ``original`` (chemin d'origine), ``deleted`` (date),
    ``size_text`` et ``size_bytes`` (``None`` si la taille est illisible).
    """
    ok, output = _run(_LIST_SCRIPT, LIST_TIMEOUT)
    if not ok:
        log(f"Corbeille : lecture impossible ({output}).", "WARNING")
        return [], f"Lecture de la Corbeille impossible : {output}"
    try:
        payload = json.loads(output)
    except (ValueError, TypeError) as exc:
        log(f"Corbeille : réponse PowerShell illisible ({exc}).", "WARNING")
        return [], "Réponse PowerShell illisible."
    if not isinstance(payload, dict) or not payload.get("available"):
        return [], "Aucune Corbeille accessible sur cette session."
    raw_items = payload.get("items")
    if not isinstance(raw_items, list):
        return [], "Liste de la Corbeille invalide."
    items: list[dict] = []
    for raw in raw_items[:MAX_ITEMS]:
        if not isinstance(raw, dict):
            continue
        index = raw.get("index")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            continue
        try:
            reported = int(raw.get("size_bytes", -1))
        except (TypeError, ValueError):
            reported = -1
        size_text = _safe_text(raw.get("size_text"), 64)
        size_bytes = reported if reported >= 0 else parse_size_text(size_text)
        items.append(
            {
                "index": index,
                "name": _safe_text(raw.get("name"), MAX_TEXT),
                "path": _safe_text(raw.get("path"), MAX_TEXT),
                "original": _safe_text(raw.get("original"), MAX_TEXT),
                "deleted": _safe_text(raw.get("deleted"), 64),
                "size_text": size_text,
                "size_bytes": size_bytes,
            }
        )
    return items, ""


def restore(index: int) -> tuple[bool, str]:
    """Restaure l'élément ``index`` de la dernière liste via le verbe Shell.

    Aucun chemin n'est transcrit dans la commande. Si le verbe est indisponible
    (localisation non reconnue) ou si l'élément reste dans la Corbeille, le
    message l'indique explicitement : aucun succès n'est jamais prétendu.
    """
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < MAX_ITEMS:
        return False, "Index de restauration invalide."
    script = _RESTORE_SCRIPT.replace("__TGC_INDEX__", str(index))
    ok, output = _run(script, ACTION_TIMEOUT)
    if not ok:
        log(f"Corbeille : restauration impossible ({output}).", "WARNING")
        return False, f"Restauration impossible : {output}"
    fields = output.split("|")
    status = fields[0] if fields else ""
    verb = fields[1] if len(fields) > 1 else ""
    name = _safe_text(fields[2], 120) if len(fields) > 2 else "élément"
    if status == "NO_BIN":
        return False, "Aucune Corbeille accessible sur cette session."
    if status == "NOT_FOUND":
        return False, "Élément introuvable dans la Corbeille (liste périmée)."
    if status == "NO_VERB":
        log("Corbeille : verbe de restauration indisponible (FR/EN non reconnu).", "WARNING")
        return False, (
            "Verbe de restauration indisponible sur cette édition Windows "
            "(libellés FR/EN non reconnus). Aucun fichier n'a été modifié ; "
            "restaure l'élément depuis l'Explorateur."
        )
    if status == "UNCONFIRMED":
        log(f"Corbeille : restauration non confirmée pour « {name} » ({verb}).", "WARNING")
        return False, (
            f"Commande « {verb} » envoyée pour « {name} », mais l'élément reste "
            "dans la Corbeille : résultat non confirmé. Vérifie dans l'Explorateur."
        )
    if status == "OK":
        log(f"Corbeille : élément restauré « {name} » via « {verb} ».")
        return True, f"Élément « {name} » restauré (verbe : {verb})."
    log(f"Corbeille : réponse de restauration inconnue ({output[:120]}).", "WARNING")
    return False, f"Réponse inattendue du système : {output[:120]}"


def empty() -> tuple[bool, str]:
    """Vide la Corbeille avec ``Clear-RecycleBin -Force`` (jamais de suppression directe)."""
    ok, output = _run(_EMPTY_SCRIPT, ACTION_TIMEOUT)
    if not ok:
        log(f"Corbeille : vidage impossible ({output}).", "WARNING")
        return False, f"Vidage impossible : {output}"
    fields = output.split("|")
    if fields and fields[0] == "OK":
        before = fields[1] if len(fields) > 1 else "?"
        after = fields[2] if len(fields) > 2 else "?"
        log(f"Corbeille vidée : {before} élément(s) avant, {after} après.")
        return True, f"Corbeille vidée : {before} élément(s) avant, {after} après."
    detail = _safe_text(fields[1], MAX_TEXT) if len(fields) > 1 else output
    return False, f"Vidage non confirmé : {detail}"


def summary(items: list[dict]) -> dict:
    """Résumé exact des éléments affichés, sans estimation."""
    known = [int(item["size_bytes"]) for item in items if isinstance(item.get("size_bytes"), int)]
    return {
        "count": len(items),
        "bytes": sum(known),
        "unknown_sizes": len(items) - len(known),
    }


def display_path(item: dict) -> str:
    """Chemin d'origine si connu, sinon chemin réel dans la Corbeille."""
    if not isinstance(item, dict):
        return "—"
    return str(item.get("original") or item.get("path") or "—")[:MAX_TEXT]
