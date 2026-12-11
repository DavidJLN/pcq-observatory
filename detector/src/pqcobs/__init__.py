"""pqcobs — détecteur de cryptographie et générateur de CBOM.

Modules (phase 1, voir CLAUDE.md) :
- knowledge : base de connaissances (crates ↔ algorithmes, classification) ;
- manifest  : niveau N1, dépendances déclarées (Cargo.toml, Cargo.lock) ;
- source    : niveau N2, analyse du code source ;
- cbom      : sortie au format CycloneDX 1.7 ;
- cli       : interface en ligne de commande (`pqcobs scan`) ;
- fetch     : téléchargement et vérification des sources d'une crate de crates.io.
"""

__version__ = "0.0.1"
