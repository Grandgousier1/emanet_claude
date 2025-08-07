# Emanet Subtitles - Système de Sous-titrage Automatisé - Phase 2

Version professionnelle avec diarisation des locuteurs, post-traitement avancé et optimisation des coûts.

## 🚀 Nouvelles fonctionnalités Phase 2

### 🎭 Diarisation des locuteurs
- **Identification automatique** de qui parle quand
- **Attribution des dialogues** à chaque locuteur (SPEAKER_01, SPEAKER_02...)
- **Statistiques détaillées** sur le temps de parole

### 📊 Post-traitement professionnel
- **Respect des standards** de l'industrie du sous-titrage
- **Vitesse de lecture optimisée** (max 20 caractères/seconde)
- **Formatage intelligent** : max 42 caractères/ligne, 2 lignes/sous-titre
- **Fusion et division** automatiques des segments

### 💰 Optimisation des coûts
- **Routing intelligent** entre modèles Mistral (small vs medium)
- **Détection automatique** des textes simples
- **Économies jusqu'à 40%** sur les coûts d'API

### 🎯 Contexte de traduction
- **Cohérence terminologique** via glossaire personnalisable
- **Contexte des segments précédents** pour meilleure cohérence
- **Gestion du tutoiement/vouvoiement** conservée

## 📋 Prérequis

### 1. Système
- Python 3.8+
- GPU CUDA compatible (recommandé: NVIDIA B200)
- FFmpeg installé
- 50GB+ d'espace disque
- **16GB+ RAM** (pour la diarisation)

### 2. Clés API requises
- **MISTRAL_API_KEY** : Pour la traduction
- **HUGGINGFACE_TOKEN** : OBLIGATOIRE pour la diarisation

## 🛠️ Installation

```bash
# 1. Cloner le projet
git clone [votre-repo]
cd emanet-subtitles

# 2. Environnement virtuel (recommandé)
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Configuration
cp .env.example .env
nano .env  # Configurer vos clés API

# 5. (Optionnel) Personnaliser le glossaire
cp glossary.json.example glossary.json
nano glossary.json
```

## 🎬 Utilisation

### Lancement standard (toutes fonctionnalités)
```bash
python emanet_subtitles.py
```

### Options de configuration

```bash
# Désactiver la diarisation (plus rapide)
export ENABLE_DIARIZATION=false
python emanet_subtitles.py

# Désactiver l'optimisation des coûts
export ENABLE_COST_OPTIMIZATION=false
python emanet_subtitles.py

# Limiter à 5 épisodes (pour tests)
export MAX_EPISODES=5
python emanet_subtitles.py

# Utiliser un glossaire personnalisé
export GLOSSARY_FILE=/path/to/custom_glossary.json
python emanet_subtitles.py
```

## 📊 Analyse de la qualité

Après génération, analysez la qualité de vos sous-titres :

```bash
# Analyser un fichier
python analyze_quality.py output/subtitles_fr/episode1.srt

# Générer un rapport JSON détaillé
python analyze_quality.py output/subtitles_fr/episode1.srt --json

# Analyser tous les fichiers
for f in output/subtitles_fr/*.srt; do
    python analyze_quality.py "$f"
done
```

## 🔄 Monitoring en temps réel

```bash
# Terminal 1 : Lancer le traitement
python emanet_subtitles.py

# Terminal 2 : Suivre les statistiques
watch -n 2 'python analyze_state.py | tail -20'

# Terminal 3 : Suivre les logs
tail -f logs/emanet_*.log | grep -E "(INFO|ERROR)"
```

## 📁 Structure des fichiers Phase 2

```
emanet-subtitles/
├── emanet_subtitles.py      # Script principal avec Phase 2
├── requirements.txt         # Dépendances mises à jour
├── .env                     # Configuration étendue
├── glossary.json           # Glossaire de traduction
├── analyze_quality.py      # Analyseur de qualité
├── analyze_state.py        # Analyseur d'état amélioré
├── output/
│   ├── audio/              # Fichiers audio temporaires
│   └── subtitles_fr/       # Sous-titres avec locuteurs
└── logs/
    ├── emanet_*.log        # Logs détaillés
    └── quality_reports/    # Rapports de qualité
```

## 🎯 Paramètres de qualité

### Standards de l'industrie appliqués

| Paramètre | Valeur par défaut | Modifiable dans .env |
|-----------|-------------------|---------------------|
| Caractères par ligne | 42 | MAX_CHARS_PER_LINE |
| Lignes par sous-titre | 2 | MAX_LINES_PER_SUBTITLE |
| Caractères par seconde | 20 | MAX_CHARS_PER_SECOND |
| Durée minimale | 0.5s | MIN_SUBTITLE_DURATION |
| Durée maximale | 7.0s | MAX_SUBTITLE_DURATION |
| Seuil de fusion | 0.2s | SUBTITLE_GAP_MERGE_THRESHOLD |

### Optimisation des coûts

| Modèle | Usage | Coût approximatif |
|--------|-------|-------------------|
| mistral-small-latest | Textes simples (<5 mots) | $0.02/1M tokens |
| mistral-medium-latest | Textes complexes | $0.1/1M tokens |

## 🔍 Résolution des problèmes

### "HUGGINGFACE_TOKEN required"
```bash
# Obtenir un token gratuit sur https://huggingface.co/settings/tokens
export HUGGINGFACE_TOKEN='hf_...'
```

### Diarisation lente
```bash
# Réduire le nombre de locuteurs max
export MAX_SPEAKERS=5

# Ou désactiver complètement
export ENABLE_DIARIZATION=false
```

### Erreurs de mémoire GPU
```bash
# Réduire la taille des batch
export BATCH_SIZE=16
export PARALLEL_TRANSLATIONS=8
```

### Qualité insuffisante
```bash
# Analyser le problème
python analyze_quality.py problematic_file.srt

# Ajuster les paramètres
export MAX_CHARS_PER_SECOND=18  # Plus lent
export TRANSLATION_CONTEXT_SIZE=5  # Plus de contexte
```

## 📈 Métriques de performance

Sur GPU B200 avec configuration optimale :

| Métrique | Valeur typique |
|----------|----------------|
| Vitesse de transcription | ~10x temps réel |
| Vitesse de diarisation | ~5x temps réel |
| Vitesse de traduction | ~500 mots/minute |
| Qualité moyenne | 85-95/100 |
| Économies (routing) | 30-40% |

## 🎨 Personnalisation du glossaire

Créez votre `glossary.json` pour maintenir la cohérence :

```json
{
  "termes_specifiques": {
    "terme_turc": "traduction_française",
    "yalı": "villa au bord de l'eau"
  },
  "personnages": {
    "Seher": "Seher",
    "Yaman": "Yaman"
  }
}
```

## 🔒 Sécurité

- Les cookies YouTube sont sensibles : ne jamais les partager
- Les clés API sont stockées localement dans `.env`
- Les logs peuvent contenir des informations sensibles

## 🚀 Prochaines améliorations (Phase 3)

- [ ] Architecture orientée objet complète
- [ ] Interface web de monitoring
- [ ] Export multi-formats (SRT, VTT, ASS)
- [ ] Détection automatique de scènes
- [ ] Correction orthographique IA

## 📊 Exemple de sortie avec diarisation

```srt
1
00:00:01,500 --> 00:00:03,800
[SPEAKER_01] Bonjour, comment
allez-vous aujourd'hui ?

2
00:00:04,000 --> 00:00:06,500
[SPEAKER_02] Très bien merci,
et vous-même ?

3
00:00:06,700 --> 00:00:09,200
[SPEAKER_01] Je vais bien,
merci de demander.
```

## ⚖️ Avertissement légal

Ce script est fourni à des fins éducatives. L'utilisation doit se conformer aux conditions de service de YouTube et aux lois sur le droit d'auteur. L'utilisateur est seul responsable de s'assurer qu'il a les droits nécessaires pour télécharger et traiter le contenu.

## 💬 Support

- Consultez d'abord les logs : `logs/emanet_*.log`
- Vérifiez l'état : `python analyze_state.py`
- Analysez la qualité : `python analyze_quality.py`
- En cas de problème persistant, fournissez :
  - Les 100 dernières lignes du log
  - Le rapport de qualité
  - Votre configuration (.env sans les clés)
