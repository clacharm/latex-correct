"""Audit document via TeXtidote.

Contrairement aux providers de correction (qui travaillent paragraphe par
paragraphe sur du texte protégé par tokens), TeXtidote est un outil
*document-level* : il analyse un fichier ``.tex`` entier et signale des
problèmes de grammaire, d'orthographe **et de style/structure** propres au
LaTeX (titres de section, références de figures, phrases trop longues...).

On utilise le format ``--output singleline``, documenté et stable :

    monfichier.tex(L25C1-L25C25): A section title should start with a capital
    letter. Suggestions: [Introduction]

Le binaire ``textidote`` (Java) doit être installé. S'il est absent, on lève
``TextidoteNotAvailable`` pour que l'appelant (bookai) puisse l'afficher
proprement plutôt que de crasher.
"""

from __future__ import annotations

import glob
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from latex_correct.errors import LatexCorrectError

logger = logging.getLogger(__name__)


class TextidoteNotAvailable(LatexCorrectError):
    """Le binaire ``textidote`` est introuvable sur le système."""


# TeXtidote colore sa sortie même en pipe : on retire les codes ANSI d'abord.
_ANSI_PATTERN = re.compile(r"\x1b\[[0-9;]*m")
# monfichier.tex(L25C1-L25C25): <reste>
_LINE_PATTERN = re.compile(r"^(?P<file>.*?)\(L(?P<sl>\d+)C(?P<sc>\d+)-L(?P<el>\d+)C(?P<ec>\d+)\):\s*(?P<rest>.*)$")
# Format réel du reste : « message. Suggestions: [a, b] (offset) "contexte" »
# - le contexte cité est en toute fin de ligne ;
# - le bloc Suggestions (suivi d'un offset entre parenthèses) le précède.
_CONTEXT_PATTERN = re.compile(r'\s*"[^"]*"\s*$')
_SUGGESTIONS_PATTERN = re.compile(r"Suggestions?\s*:\s*\[(?P<body>.*)\]\s*(?:\(\d+\))?\s*$")
_TRAILING_DOTS_PATTERN = re.compile(r"\.\s*\.+$")

# « class file version 69.0 » → Java 25 (offset historique de 44).
_CLASS_VERSION_PATTERN = re.compile(r"class file version (\d+)")
_JAVA_VERSION_PATTERN = re.compile(r'version "(\d+)(?:\.(\d+))?')
_JAVA_CLASS_OFFSET = 44

# Emplacements usuels de JDK à explorer si le Java par défaut est trop ancien.
_JAVA_HOME_GLOBS = (
    "/opt/homebrew/opt/openjdk*/libexec/openjdk.jdk/Contents/Home",  # macOS arm (brew)
    "/usr/local/opt/openjdk*/libexec/openjdk.jdk/Contents/Home",  # macOS intel (brew)
    "/Library/Java/JavaVirtualMachines/*/Contents/Home",  # macOS système
    "/usr/lib/jvm/*",  # Linux
)


def _required_java_from_stderr(stderr: str) -> int | None:
    """Déduit la version majeure de Java requise d'un UnsupportedClassVersionError."""
    if "UnsupportedClassVersionError" not in stderr:
        return None
    m = _CLASS_VERSION_PATTERN.search(stderr)
    if m is None:
        return None
    return int(m.group(1)) - _JAVA_CLASS_OFFSET


def _candidate_java_homes() -> list[Path]:
    """Liste les JAVA_HOME candidats sur la machine (macOS brew/système, Linux)."""
    homes: list[Path] = []
    for pattern in _JAVA_HOME_GLOBS:
        homes.extend(Path(p) for p in glob.glob(pattern))
    return homes


def _java_major(home: Path) -> int | None:
    """Version majeure du JDK situé en ``home``, ou None si introuvable/illisible."""
    java_bin = home / "bin" / "java"
    if not java_bin.is_file():
        return None
    try:
        result = subprocess.run(  # noqa: S603
            [str(java_bin), "-version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    m = _JAVA_VERSION_PATTERN.search(result.stderr or result.stdout)
    if m is None:
        return None
    major = int(m.group(1))
    if major == 1 and m.group(2):  # ancien schéma « 1.8 » → 8
        return int(m.group(2))
    return major


def _find_compatible_java_home(min_major: int) -> Path | None:
    """Trouve le JDK installé de version la plus haute ≥ ``min_major``."""
    best: Path | None = None
    best_major = -1
    for home in _candidate_java_homes():
        major = _java_major(home)
        if major is not None and major >= min_major and major > best_major:
            best, best_major = home, major
    return best


def _run_textidote(
    cmd: list[str], timeout: float, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Lance TeXtidote (sans check : code non nul = problèmes trouvés)."""
    try:
        return subprocess.run(  # noqa: S603
            cmd, capture_output=True, text=True, timeout=timeout, env=env
        )
    except subprocess.TimeoutExpired as exc:
        raise LatexCorrectError(f"TeXtidote : délai dépassé ({timeout}s)") from exc
    except OSError as exc:
        raise LatexCorrectError(f"TeXtidote : exécution impossible : {exc}") from exc


@dataclass(frozen=True)
class AuditWarning:
    """Un avertissement TeXtidote localisé dans le fichier source."""

    line: int
    column: int
    end_line: int
    end_column: int
    message: str
    suggestions: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AuditResult:
    """Résultat d'un audit TeXtidote sur un fichier."""

    warnings: list[AuditWarning]

    @property
    def n_warnings(self) -> int:
        return len(self.warnings)


def _parse_singleline(stdout: str) -> list[AuditWarning]:
    """Parse la sortie ``--output singleline`` de TeXtidote.

    Les lignes non reconnues (en-têtes, totaux, lignes vides) sont ignorées.
    """
    warnings: list[AuditWarning] = []
    for raw in stdout.splitlines():
        line = _ANSI_PATTERN.sub("", raw).strip()
        if not line:
            continue
        m = _LINE_PATTERN.match(line)
        if m is None:
            continue
        # Retire le contexte cité en fin de ligne ("...").
        rest = _CONTEXT_PATTERN.sub("", m.group("rest")).strip()
        suggestions: list[str] = []
        sm = _SUGGESTIONS_PATTERN.search(rest)
        if sm is not None:
            body = sm.group("body").strip()
            if body:
                suggestions = [s.strip() for s in body.split(",") if s.strip()]
            # Retire « Suggestions: [...] (offset) » du message affiché.
            rest = rest[: sm.start()].rstrip()
        message = _TRAILING_DOTS_PATTERN.sub(".", rest).strip()
        warnings.append(
            AuditWarning(
                line=int(m.group("sl")),
                column=int(m.group("sc")),
                end_line=int(m.group("el")),
                end_column=int(m.group("ec")),
                message=message,
                suggestions=suggestions,
            )
        )
    return warnings


def run_textidote_audit(
    path: Path,
    language: str = "fr",
    binary: str = "textidote",
    timeout: float = 180.0,
) -> AuditResult:
    """Lance TeXtidote sur ``path`` et retourne les avertissements.

    Args:
        path : fichier ``.tex`` à auditer.
        language : code court à deux lettres (``fr``, ``en``...).
        binary : nom/chemin de l'exécutable TeXtidote.
        timeout : délai max en secondes.

    Raises:
        TextidoteNotAvailable : si le binaire est introuvable.
        LatexCorrectError : si l'exécution échoue (timeout, erreur d'I/O).
    """
    if shutil.which(binary) is None:
        raise TextidoteNotAvailable(f"Binaire « {binary} » introuvable. Installer TeXtidote pour activer l'audit.")
    cmd = [binary, "--check", language, "--output", "singleline", str(path)]
    logger.info("Audit TeXtidote : %s", " ".join(cmd))
    result = _run_textidote(cmd, timeout)
    warnings = _parse_singleline(result.stdout)
    if warnings:
        return AuditResult(warnings=warnings)

    # Pas de warnings : soit le document est propre (code 0), soit vrai échec.
    # Un stdout vide + code non nul + stderr = échec (TeXtidote ne s'est pas
    # exécuté). Cas fréquent : le binaire est compilé pour un Java plus récent
    # que celui par défaut. On tente alors de trouver un JDK compatible et de
    # relancer automatiquement, sans config manuelle.
    if result.returncode != 0 and not result.stdout.strip() and result.stderr.strip():
        min_java = _required_java_from_stderr(result.stderr)
        if min_java is not None:
            home = _find_compatible_java_home(min_java)
            if home is not None:
                logger.info(
                    "TeXtidote : Java par défaut trop ancien (requiert %d). Relance avec JAVA_HOME=%s",
                    min_java,
                    home,
                )
                env = {
                    **os.environ,
                    "JAVA_HOME": str(home),
                    "PATH": f"{home / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
                }
                result = _run_textidote(cmd, timeout, env=env)
                warnings = _parse_singleline(result.stdout)
                if warnings or result.returncode == 0:
                    return AuditResult(warnings=warnings)
        first_line = result.stderr.strip().splitlines()[0]
        raise LatexCorrectError(f"TeXtidote a échoué : {first_line}")
    return AuditResult(warnings=warnings)
