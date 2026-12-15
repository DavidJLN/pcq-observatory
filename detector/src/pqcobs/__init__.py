"""pqcobs — détecteur de cryptographie et générateur de CBOM.

Modules (phase 1, voir CLAUDE.md) :
- knowledge : base de connaissances (crates ↔ algorithmes, classification) ;
- manifest  : niveau N1, dépendances déclarées (Cargo.toml, Cargo.lock) ;
- source    : niveau N2, analyse du code source ;
- cbom      : sortie au format CycloneDX 1.7 ;
- cli       : interface en ligne de commande (`pqcobs scan`, `pqcobs summary`) ;
- fetch     : téléchargement et vérification des sources d'une crate de crates.io ;
- summary   : résumé markdown d'un CBOM, pour un humain (phase 4).
"""

# Seule source de la version (le pyproject la lit ici). Elle entre aussi dans le CBOM et dans
# l'empreinte du détecteur : la changer fait rescanner toute la population.
__version__ = "0.2.0"
