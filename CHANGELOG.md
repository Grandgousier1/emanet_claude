# CHANGELOG - Emanet Subtitles

Tous les changements notables de ce projet sont documentés dans ce fichier.

## [2.0.0] - Phase 2 - 2024-01-XX

### 🎉 Nouvelles fonctionnalités majeures

#### 🎭 **Diarisation des locuteurs**
- Identification automatique de qui parle quand dans les dialogues
- Attribution des segments à chaque locuteur (SPEAKER_01, SPEAKER_02, etc.)
- Utilisation de pyannote.audio avec modèles de pointe
- Statistiques détaillées sur le temps de parole par locuteur
- Support configurable (1-10 locuteurs)

#### 📊 **Post-traitement professionnel des sous-titres**
- Respect des standards de l'industrie du sous-titrage
- Vitesse de lecture optimisée (max 20 caractères/seconde configurable)
- Formatage intelligent : max 42 caractères/ligne, 2 lignes max/sous-titre
- Fusion automatique des segments trop courts
- Division intelligente des segments trop longs
- Ajustement automatique du timing pour éviter les chevauchements

#### 💰 **Optimisation des coûts de traduction**
- Routing intelligent entre modèles Mistral (small vs medium)
- Détection automatique des textes simples (<5 mots)
- Économies estimées : 30-40% sur les coûts d'API
- Suivi détaillé de l'utilisation des tokens
- Estimation des coûts en temps réel

#### 🎯 **Contexte de traduction amélioré**
- Prise en compte des 3 segments précédents pour cohérence
- Système de glossaire personnalisable (JSON)
- Maintien de la cohérence terminologique
- Détection du niveau de formalité (tu/vous)
- Support des termes spécifiques à la série

#### 🔍 **Analyse VAD (Voice Activity Detection)**
- Détection automatique de la présence de voix
- Évite le traitement des vidéos sans dialogue
- Économies significatives de temps GPU

### 🛠️ Améliorations techniques

#### Architecture
- Introduction de classes dataclass pour les segments
- Nouveau système de routing pour la traduction
- Post-processeur modulaire pour les sous-titres
- Gestionnaire de contexte et glossaire

#### État et monitoring
- Version 2.0 du format d'état
- Suivi des coûts intégré
- Nouvelles statistiques (diarisation, segments, locuteurs)
- Support des nouveaux statuts (ANALYZING, DIARIZING, POST_PROCESSING)

#### Configuration
- 20+ nouvelles variables d'environnement
- Support complet dans .env
- Valeurs par défaut optimisées pour production
- Configuration granulaire du post-traitement

### 📚 Nouveaux outils

#### `analyze_quality.py`
- Analyse complète de la qualité des sous-titres
- Score de qualité sur 100
- Détection des problèmes (timing, vitesse, formatage)
- Rapport JSON exportable
- Recommandations automatiques

#### `monitor.py`
- Interface temps réel avec ncurses
- Visualisation des statistiques en direct
- Suivi des coûts
- Logs intégrés
- Barres de progression

#### `benchmark.py`
- Test de performance du système
- Mesure des temps de chargement
- Analyse de l'utilisation mémoire
- Score de performance global
- Recommandations d'optimisation

#### `migrate_to_phase2.py`
- Migration automatique Phase 1 → Phase 2
- Sauvegarde des fichiers existants
- Mise à jour de la configuration
- Vérification des dépendances

### 📝 Documentation

- README complètement réécrit avec toutes les fonctionnalités Phase 2
- Exemples de configuration détaillés
- Guide de résolution des problèmes étendu
- Métriques de performance documentées

### 🐛 Corrections

- Meilleure gestion de la compatibilité WhisperX
- Gestion robuste des erreurs de diarisation
- Support amélioré des caractères Unicode
- Correction des problèmes de timing dans les SRT

### ⚡ Optimisations

- Détection automatique du GPU B200 améliorée
- Parallélisation optimisée pour la diarisation
- Gestion mémoire plus efficace
- Cache des modèles pour chargement plus rapide

## [1.0.0] - Phase 1 - 2024-01-XX

### Fonctionnalités initiales

#### Fondations
- Gestion d'état persistant pour reprise après interruption
- Configuration flexible via variables d'environnement
- Logging structuré avec rotation
- Support des chemins relatifs

#### Traitement
- Téléchargement audio depuis YouTube
- Transcription avec WhisperX
- Traduction avec Mistral API
- Génération de fichiers SRT

#### Outils
- `check_install.py` : Vérification de l'installation
- `analyze_state.py` : Analyse de l'état de traitement

### Configuration
- Support .env avec template
- Détection automatique du GPU
- Optimisations spécifiques B200

### Documentation
- README détaillé
- Guide d'installation
- Résolution des problèmes de base

---

## Conventions

- **[MAJOR.MINOR.PATCH]** selon [Semantic Versioning](https://semver.org/)
- **MAJOR** : Changements incompatibles avec les versions précédentes
- **MINOR** : Nouvelles fonctionnalités compatibles
- **PATCH** : Corrections de bugs compatibles

## Roadmap Phase 3

- [ ] Architecture orientée objet complète
- [ ] Interface web de monitoring
- [ ] Export multi-formats (VTT, ASS, etc.)
- [ ] API REST pour intégration
- [ ] Tests unitaires complets
- [ ] CI/CD avec GitHub Actions
- [ ] Docker compose pour déploiement facile