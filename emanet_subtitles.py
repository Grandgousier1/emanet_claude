#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
==================================================================================================
EMANET SUBTITLES - SYSTÈME DE SOUS-TITRAGE AUTOMATISÉ - PHASE 2
==================================================================================================
Version avec :
- Diarisation des locuteurs (qui parle quand)
- Post-traitement professionnel des sous-titres
- Contexte de traduction pour cohérence
- Optimisation des coûts (routing intelligent)

Utilisation:
1. Installer les dépendances : pip install -r requirements.txt
2. Configurer les variables d'environnement (voir .env.example)
3. Lancer : python emanet_subtitles.py
==================================================================================================
"""

# Imports standards
import os
import re
import subprocess
import time
import gc
import shutil
import sys
import signal
import json
import logging
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import wraps
from typing import Dict, List, Optional, Tuple, Any, Union
from datetime import datetime
from enum import Enum
from dataclasses import dataclass, asdict
import statistics

# Imports tiers
import torch
import torchaudio
import whisperx
import numpy as np
from tqdm import tqdm
from mistralai import Mistral
import yaml
from dotenv import load_dotenv
from pyannote.audio import Pipeline

# Chargement des variables d'environnement
load_dotenv()

# ====================================================================================
# CONFIGURATION
# ====================================================================================

class ProcessingStatus(Enum):
    """États possibles pour le traitement d'une vidéo."""
    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    ANALYZING = "analyzing"  # Nouveau : analyse audio (VAD)
    TRANSCRIBING = "transcribing"
    TRANSCRIBED = "transcribed"
    DIARIZING = "diarizing"  # Nouveau : diarisation
    DIARIZED = "diarized"
    TRANSLATING = "translating"
    TRANSLATED = "translated"
    POST_PROCESSING = "post_processing"  # Nouveau : post-traitement
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"

@dataclass
class SubtitleSegment:
    """Représente un segment de sous-titre avec toutes les métadonnées."""
    start: float
    end: float
    text: str
    speaker: Optional[str] = None
    original_text: Optional[str] = None
    confidence: float = 1.0
    
    @property
    def duration(self) -> float:
        return self.end - self.start
    
    @property
    def char_per_second(self) -> float:
        return len(self.text) / self.duration if self.duration > 0 else 0

# Configuration centralisée
BASE_DIR = Path(__file__).resolve().parent
CONFIG = {
    # --- Chemins configurables ---
    'BASE_DIR': BASE_DIR,
    'OUTPUT_DIR': os.getenv('OUTPUT_DIR', str(BASE_DIR / "output")),
    'COOKIES_FILE': os.getenv('COOKIES_FILE', str(BASE_DIR / "youtube_cookies.txt")),
    'STATE_FILE': os.getenv('STATE_FILE', str(BASE_DIR / "processing_state.json")),
    'LOG_DIR': os.getenv('LOG_DIR', str(BASE_DIR / "logs")),
    
    # --- Paramètres du projet ---
    'PLAYLIST_URL': os.getenv('PLAYLIST_URL', "https://www.youtube.com/playlist?list=PLAfof34K3azUs027U4FAUPn7f7IwVLtBA"),
    'LANGUAGE_CODE': os.getenv('LANGUAGE_CODE', "tr"),
    'TARGET_LANGUAGE': os.getenv('TARGET_LANGUAGE', "fr"),
    'MAX_EPISODES': int(os.getenv('MAX_EPISODES', 0)) or None,

    # --- Clés API ---
    'MISTRAL_API_KEY': os.getenv('MISTRAL_API_KEY', ''),
    'HUGGINGFACE_TOKEN': os.getenv('HUGGINGFACE_TOKEN', ''),

    # --- Paramètres de performance ---
    'WHISPER_MODEL': os.getenv('WHISPER_MODEL', "large-v3"),
    'COMPUTE_TYPE': os.getenv('COMPUTE_TYPE', "float16"),
    'BATCH_SIZE': int(os.getenv('BATCH_SIZE', 32)),

    # --- Diarisation ---
    'ENABLE_DIARIZATION': os.getenv('ENABLE_DIARIZATION', 'true').lower() == 'true',
    'DIARIZATION_MODEL': os.getenv('DIARIZATION_MODEL', 'pyannote/speaker-diarization-3.1'),
    'MIN_SPEAKERS': int(os.getenv('MIN_SPEAKERS', 1)),
    'MAX_SPEAKERS': int(os.getenv('MAX_SPEAKERS', 10)),

    # --- Post-traitement SRT ---
    'MAX_CHARS_PER_LINE': int(os.getenv('MAX_CHARS_PER_LINE', 42)),
    'MAX_LINES_PER_SUBTITLE': int(os.getenv('MAX_LINES_PER_SUBTITLE', 2)),
    'MAX_CHARS_PER_SECOND': float(os.getenv('MAX_CHARS_PER_SECOND', 20.0)),
    'MIN_SUBTITLE_DURATION': float(os.getenv('MIN_SUBTITLE_DURATION', 0.5)),
    'MAX_SUBTITLE_DURATION': float(os.getenv('MAX_SUBTITLE_DURATION', 7.0)),
    'SUBTITLE_GAP_MERGE_THRESHOLD': float(os.getenv('SUBTITLE_GAP_MERGE_THRESHOLD', 0.2)),

    # --- Optimisation des coûts ---
    'ENABLE_COST_OPTIMIZATION': os.getenv('ENABLE_COST_OPTIMIZATION', 'true').lower() == 'true',
    'SIMPLE_TRANSLATION_THRESHOLD': int(os.getenv('SIMPLE_TRANSLATION_THRESHOLD', 5)),  # mots
    'CHEAP_MODEL': os.getenv('CHEAP_MODEL', 'mistral-small-latest'),
    'EXPENSIVE_MODEL': os.getenv('EXPENSIVE_MODEL', 'mistral-medium-latest'),

    # --- Contexte de traduction ---
    'TRANSLATION_CONTEXT_SIZE': int(os.getenv('TRANSLATION_CONTEXT_SIZE', 3)),  # segments précédents
    'ENABLE_GLOSSARY': os.getenv('ENABLE_GLOSSARY', 'true').lower() == 'true',
    'GLOSSARY_FILE': os.getenv('GLOSSARY_FILE', str(BASE_DIR / "glossary.json")),

    # --- Parallélisation ---
    'EPISODE_BATCH_SIZE': int(os.getenv('EPISODE_BATCH_SIZE', 20)),
    'PARALLEL_DOWNLOADS': int(os.getenv('PARALLEL_DOWNLOADS', 1)),
    'PARALLEL_TRANSLATIONS': int(os.getenv('PARALLEL_TRANSLATIONS', 16)),

    # --- Timeouts et retries ---
    'DOWNLOAD_TIMEOUT': int(os.getenv('DOWNLOAD_TIMEOUT', 1200)),
    'TRANSLATION_RETRY': int(os.getenv('TRANSLATION_RETRY', 3)),
    'TRANSLATION_BACKOFF': int(os.getenv('TRANSLATION_BACKOFF', 2)),
    
    # --- Options YouTube ---
    'USE_COOKIES': os.getenv('USE_COOKIES', 'true').lower() == 'true',
}

# ====================================================================================
# CONFIGURATION DU LOGGING
# ====================================================================================

def setup_logging():
    """Configure le système de logging structuré."""
    log_dir = Path(CONFIG['LOG_DIR'])
    log_dir.mkdir(exist_ok=True)
    
    # Format détaillé pour les fichiers
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Format simple pour la console
    console_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # Handler pour fichier principal
    log_file = log_dir / f"emanet_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)
    
    # Handler pour fichier d'erreurs uniquement
    error_file = log_dir / f"errors_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    error_handler = logging.FileHandler(error_file, encoding='utf-8')
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_formatter)
    
    # Handler pour console
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(console_formatter)
    
    # Configuration du logger racine
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(error_handler)
    root_logger.addHandler(console_handler)
    
    # Réduire le niveau de certains loggers verbeux
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    
    return log_file

# Initialisation du logging
log_file_path = setup_logging()
logger = logging.getLogger(__name__)

# ====================================================================================
# GESTION D'ÉTAT AMÉLIORÉE
# ====================================================================================

class StateManager:
    """Gestionnaire d'état persistant amélioré avec support Phase 2."""
    
    def __init__(self, state_file: str):
        self.state_file = Path(state_file)
        self.state = self._load_state()
        logger.info(f"StateManager initialisé avec {self.state_file}")
    
    def _load_state(self) -> Dict[str, Any]:
        """Charge l'état depuis le fichier JSON."""
        if self.state_file.exists():
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                logger.info(f"État chargé : {len(state.get('videos', {}))} vidéos en cours")
                
                # Migration vers la nouvelle structure si nécessaire
                if 'version' not in state:
                    state['version'] = '2.0'
                    state['cost_tracking'] = {
                        'total_tokens': 0,
                        'cheap_model_tokens': 0,
                        'expensive_model_tokens': 0,
                        'estimated_cost_usd': 0.0
                    }
                
                return state
            except Exception as e:
                logger.error(f"Erreur chargement état : {e}")
                return self._init_state()
        else:
            return self._init_state()
    
    def _init_state(self) -> Dict[str, Any]:
        """Initialise un nouvel état v2."""
        return {
            'version': '2.0',
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'playlist_url': CONFIG['PLAYLIST_URL'],
            'videos': {},
            'statistics': {
                'total': 0,
                'completed': 0,
                'failed': 0,
                'skipped': 0,
                'with_diarization': 0,
                'total_segments': 0,
                'total_speakers_detected': 0
            },
            'cost_tracking': {
                'total_tokens': 0,
                'cheap_model_tokens': 0,
                'expensive_model_tokens': 0,
                'estimated_cost_usd': 0.0
            }
        }
    
    def save(self):
        """Sauvegarde l'état dans le fichier JSON."""
        self.state['updated_at'] = datetime.now().isoformat()
        try:
            # Écriture atomique pour éviter la corruption
            temp_file = self.state_file.with_suffix('.tmp')
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(self.state, f, indent=2, ensure_ascii=False)
            temp_file.replace(self.state_file)
            logger.debug("État sauvegardé avec succès")
        except Exception as e:
            logger.error(f"Erreur sauvegarde état : {e}")
    
    def update_cost_tracking(self, tokens: int, model: str, estimated_cost: float = 0.0):
        """Met à jour le suivi des coûts."""
        self.state['cost_tracking']['total_tokens'] += tokens
        
        if 'small' in model.lower() or 'cheap' in model.lower():
            self.state['cost_tracking']['cheap_model_tokens'] += tokens
        else:
            self.state['cost_tracking']['expensive_model_tokens'] += tokens
        
        self.state['cost_tracking']['estimated_cost_usd'] += estimated_cost
        self.save()
    
    def get_video_status(self, video_id: str) -> ProcessingStatus:
        """Récupère le statut d'une vidéo."""
        video_data = self.state['videos'].get(video_id, {})
        status_str = video_data.get('status', ProcessingStatus.PENDING.value)
        try:
            return ProcessingStatus(status_str)
        except ValueError:
            return ProcessingStatus.PENDING
    
    def update_video_status(self, video_id: str, status: ProcessingStatus, 
                          data: Optional[Dict] = None):
        """Met à jour le statut d'une vidéo."""
        if video_id not in self.state['videos']:
            self.state['videos'][video_id] = {
                'created_at': datetime.now().isoformat()
            }
        
        video_data = self.state['videos'][video_id]
        video_data['status'] = status.value
        video_data['updated_at'] = datetime.now().isoformat()
        
        if data:
            video_data.update(data)
        
        # Mise à jour des statistiques
        if status == ProcessingStatus.COMPLETED:
            self.state['statistics']['completed'] += 1
            if video_data.get('has_diarization'):
                self.state['statistics']['with_diarization'] += 1
        elif status == ProcessingStatus.FAILED:
            self.state['statistics']['failed'] += 1
        elif status == ProcessingStatus.SKIPPED:
            self.state['statistics']['skipped'] += 1
        
        self.save()
        logger.debug(f"Vidéo {video_id} mise à jour : {status.value}")
    
    def get_video_data(self, video_id: str) -> Dict[str, Any]:
        """Récupère toutes les données d'une vidéo."""
        return self.state['videos'].get(video_id, {})
    
    def should_process_video(self, video_id: str) -> bool:
        """Détermine si une vidéo doit être traitée."""
        status = self.get_video_status(video_id)
        return status not in [ProcessingStatus.COMPLETED, ProcessingStatus.SKIPPED]
    
    def get_statistics(self) -> Dict[str, Any]:
        """Retourne les statistiques de traitement."""
        return {
            **self.state['statistics'],
            **self.state['cost_tracking']
        }

# ====================================================================================
# GLOSSAIRE ET CONTEXTE
# ====================================================================================

class TranslationGlossary:
    """Gestionnaire de glossaire pour cohérence terminologique."""
    
    def __init__(self, glossary_file: Optional[str] = None):
        self.glossary = {}
        if glossary_file and Path(glossary_file).exists():
            self.load_glossary(glossary_file)
        else:
            self.init_default_glossary()
    
    def init_default_glossary(self):
        """Initialise un glossaire par défaut pour les séries turques."""
        self.glossary = {
            # Termes de parenté
            "anne": "maman",
            "baba": "papa",
            "abla": "grande sœur",
            "abi": "grand frère",
            "teyze": "tante",
            "amca": "oncle",
            
            # Expressions courantes
            "inşallah": "si Dieu le veut",
            "maşallah": "que Dieu protège",
            "hayırlı olsun": "que ce soit béni",
            
            # Titres
            "bey": "monsieur",
            "hanım": "madame",
            "hoca": "maître",
        }
    
    def load_glossary(self, glossary_file: str):
        """Charge un glossaire depuis un fichier JSON."""
        try:
            with open(glossary_file, 'r', encoding='utf-8') as f:
                self.glossary = json.load(f)
            logger.info(f"Glossaire chargé : {len(self.glossary)} termes")
        except Exception as e:
            logger.error(f"Erreur chargement glossaire : {e}")
            self.init_default_glossary()
    
    def apply_to_text(self, text: str) -> str:
        """Applique le glossaire à un texte."""
        result = text
        for term, translation in self.glossary.items():
            # Remplacement sensible à la casse avec limites de mots
            pattern = rf'\b{re.escape(term)}\b'
            result = re.sub(pattern, translation, result, flags=re.IGNORECASE)
        return result

class TranslationContext:
    """Gestionnaire de contexte pour améliorer la cohérence."""
    
    def __init__(self, context_size: int = 3):
        self.context_size = context_size
        self.history = []
        self.speaker_names = {}  # Mapping speaker_id -> nom détecté
        self.formality_level = None  # tu/vous
    
    def add_segment(self, segment: SubtitleSegment):
        """Ajoute un segment au contexte."""
        self.history.append(segment)
        if len(self.history) > self.context_size:
            self.history.pop(0)
    
    def get_context_prompt(self, current_text: str) -> str:
        """Génère un prompt avec contexte pour la traduction."""
        if not self.history:
            return ""
        
        context_lines = []
        for seg in self.history[-self.context_size:]:
            if seg.speaker and seg.text:
                context_lines.append(f"{seg.speaker}: {seg.text}")
            elif seg.text:
                context_lines.append(seg.text)
        
        return "\n".join(context_lines)
    
    def detect_formality(self, text: str):
        """Détecte le niveau de formalité (tu/vous)."""
        # Simpliste : détection basée sur des indices
        if any(word in text.lower() for word in ["sen", "sana", "senin"]):
            self.formality_level = "tu"
        elif any(word in text.lower() for word in ["siz", "size", "sizin"]):
            self.formality_level = "vous"

# ====================================================================================
# DÉTECTION D'ACTIVITÉ VOCALE (VAD)
# ====================================================================================

def analyze_audio_with_vad(audio_path: Path, models: Dict) -> Dict[str, Any]:
    """Analyse l'audio avec VAD pour détecter la présence de voix."""
    logger.info("Analyse VAD de l'audio...")
    
    try:
        # Utilisation de pyannote VAD (déjà dans les dépendances)
        if 'vad' not in models:
            from pyannote.audio import Model
            model = Model.from_pretrained("pyannote/segmentation-3.0", 
                                         use_auth_token=CONFIG['HUGGINGFACE_TOKEN'])
            models['vad'] = model
        
        # Chargement et analyse
        from pyannote.audio import Inference
        inference = Inference(models['vad'], device="cuda")
        
        # Analyse
        segmentation = inference(str(audio_path))
        
        # Calcul des statistiques
        speech_duration = 0.0
        speech_segments = []
        
        for segment in segmentation.itersegments():
            duration = segment.end - segment.start
            speech_duration += duration
            speech_segments.append({
                'start': segment.start,
                'end': segment.end,
                'duration': duration
            })
        
        # Durée totale de l'audio
        audio = whisperx.load_audio(str(audio_path))
        total_duration = len(audio) / 16000  # 16kHz
        
        speech_ratio = speech_duration / total_duration if total_duration > 0 else 0
        
        result = {
            'has_speech': speech_ratio > 0.01,  # Au moins 1% de parole
            'speech_ratio': speech_ratio,
            'speech_duration': speech_duration,
            'total_duration': total_duration,
            'num_speech_segments': len(speech_segments)
        }
        
        logger.info(f"VAD: {speech_ratio:.1%} de parole détectée ({speech_duration:.1f}s sur {total_duration:.1f}s)")
        
        return result
        
    except Exception as e:
        logger.error(f"Erreur VAD : {e}")
        # Fallback : on suppose qu'il y a de la parole
        return {
            'has_speech': True,
            'speech_ratio': 1.0,
            'speech_duration': 0,
            'total_duration': 0,
            'num_speech_segments': 0
        }

# ====================================================================================
# DIARISATION DES LOCUTEURS
# ====================================================================================

def diarize_audio(audio_path: Path, models: Dict, num_speakers: Optional[int] = None) -> Dict[str, Any]:
    """Effectue la diarisation pour identifier qui parle quand."""
    logger.info("Diarisation des locuteurs...")
    
    try:
        # Chargement du pipeline de diarisation
        if 'diarization' not in models:
            pipeline = Pipeline.from_pretrained(
                CONFIG['DIARIZATION_MODEL'],
                use_auth_token=CONFIG['HUGGINGFACE_TOKEN']
            )
            models['diarization'] = pipeline
        
        pipeline = models['diarization']
        
        # Configuration
        diarization_params = {
            "min_speakers": CONFIG['MIN_SPEAKERS'],
            "max_speakers": CONFIG['MAX_SPEAKERS']
        }
        
        if num_speakers:
            diarization_params["num_speakers"] = num_speakers
        
        # Diarisation
        diarization = pipeline(str(audio_path), **diarization_params)
        
        # Extraction des segments par locuteur
        speaker_segments = {}
        speaker_durations = {}
        
        for turn, _, speaker in diarization.itertracks(yield_label=True):
            if speaker not in speaker_segments:
                speaker_segments[speaker] = []
                speaker_durations[speaker] = 0.0
            
            speaker_segments[speaker].append({
                'start': turn.start,
                'end': turn.end,
                'duration': turn.end - turn.start
            })
            speaker_durations[speaker] += turn.end - turn.start
        
        # Tri des locuteurs par temps de parole
        sorted_speakers = sorted(speaker_durations.items(), 
                               key=lambda x: x[1], reverse=True)
        
        # Renommage des locuteurs
        speaker_mapping = {}
        for i, (old_speaker, duration) in enumerate(sorted_speakers):
            new_speaker = f"SPEAKER_{i+1:02d}"
            speaker_mapping[old_speaker] = new_speaker
            logger.info(f"{new_speaker}: {duration:.1f}s de parole")
        
        # Conversion vers le nouveau format
        final_segments = {}
        for old_speaker, segments in speaker_segments.items():
            new_speaker = speaker_mapping[old_speaker]
            final_segments[new_speaker] = segments
        
        result = {
            'speakers': list(speaker_mapping.values()),
            'num_speakers': len(speaker_mapping),
            'speaker_segments': final_segments,
            'speaker_durations': {speaker_mapping[k]: v for k, v in speaker_durations.items()},
            'diarization': diarization  # Pour l'alignement avec whisperx
        }
        
        logger.info(f"Diarisation terminée : {len(result['speakers'])} locuteurs détectés")
        return result
        
    except Exception as e:
        logger.error(f"Erreur diarisation : {e}")
        return None

# ====================================================================================
# POST-TRAITEMENT DES SOUS-TITRES
# ====================================================================================

class SubtitlePostProcessor:
    """Post-traitement professionnel des sous-titres."""
    
    def __init__(self, config: Dict):
        self.config = config
        self.max_chars_per_line = config['MAX_CHARS_PER_LINE']
        self.max_lines = config['MAX_LINES_PER_SUBTITLE']
        self.max_cps = config['MAX_CHARS_PER_SECOND']
        self.min_duration = config['MIN_SUBTITLE_DURATION']
        self.max_duration = config['MAX_SUBTITLE_DURATION']
        self.gap_threshold = config['SUBTITLE_GAP_MERGE_THRESHOLD']
    
    def process_segments(self, segments: List[SubtitleSegment]) -> List[SubtitleSegment]:
        """Applique toutes les règles de post-traitement."""
        if not segments:
            return segments
        
        # 1. Fusionner les segments trop courts du même locuteur
        segments = self._merge_short_segments(segments)
        
        # 2. Diviser les segments trop longs
        segments = self._split_long_segments(segments)
        
        # 3. Ajuster le timing
        segments = self._adjust_timing(segments)
        
        # 4. Formater le texte pour l'affichage
        segments = self._format_text_display(segments)
        
        # 5. Vérifier les contraintes CPS
        segments = self._check_reading_speed(segments)
        
        return segments
    
    def _merge_short_segments(self, segments: List[SubtitleSegment]) -> List[SubtitleSegment]:
        """Fusionne les segments courts consécutifs du même locuteur."""
        if len(segments) <= 1:
            return segments
        
        merged = []
        current = segments[0]
        
        for next_seg in segments[1:]:
            # Conditions de fusion
            same_speaker = current.speaker == next_seg.speaker
            small_gap = (next_seg.start - current.end) < self.gap_threshold
            short_duration = current.duration < self.min_duration
            combined_ok = (current.duration + next_seg.duration) < self.max_duration
            
            if same_speaker and small_gap and (short_duration or combined_ok):
                # Fusionner
                current = SubtitleSegment(
                    start=current.start,
                    end=next_seg.end,
                    text=f"{current.text} {next_seg.text}",
                    speaker=current.speaker,
                    original_text=f"{current.original_text or ''} {next_seg.original_text or ''}".strip(),
                    confidence=min(current.confidence, next_seg.confidence)
                )
            else:
                merged.append(current)
                current = next_seg
        
        merged.append(current)
        
        logger.debug(f"Fusion : {len(segments)} → {len(merged)} segments")
        return merged
    
    def _split_long_segments(self, segments: List[SubtitleSegment]) -> List[SubtitleSegment]:
        """Divise les segments trop longs."""
        result = []
        
        for segment in segments:
            if segment.duration > self.max_duration or segment.char_per_second > self.max_cps:
                # Découpage nécessaire
                parts = self._split_text_intelligently(segment.text)
                
                if len(parts) > 1:
                    # Répartir le temps proportionnellement
                    total_chars = sum(len(p) for p in parts)
                    current_time = segment.start
                    
                    for part in parts:
                        proportion = len(part) / total_chars
                        part_duration = segment.duration * proportion
                        
                        result.append(SubtitleSegment(
                            start=current_time,
                            end=current_time + part_duration,
                            text=part.strip(),
                            speaker=segment.speaker,
                            original_text=segment.original_text,
                            confidence=segment.confidence
                        ))
                        
                        current_time += part_duration
                else:
                    result.append(segment)
            else:
                result.append(segment)
        
        return result
    
    def _split_text_intelligently(self, text: str) -> List[str]:
        """Découpe intelligente du texte en respectant la grammaire."""
        # Points de découpe prioritaires
        split_chars = ['. ', '? ', '! ', ', ', ' - ', '; ']
        
        # Essayer de découper aux points naturels
        for char in split_chars:
            if char in text:
                parts = text.split(char)
                # Réattacher le caractère de ponctuation
                parts = [p + char.strip() if i < len(parts)-1 else p 
                        for i, p in enumerate(parts)]
                
                # Vérifier que les parties ne sont pas trop courtes
                if all(len(p.strip()) > 10 for p in parts if p.strip()):
                    return [p.strip() for p in parts if p.strip()]
        
        # Fallback : découpage par nombre de mots
        words = text.split()
        if len(words) > 10:
            mid = len(words) // 2
            return [' '.join(words[:mid]), ' '.join(words[mid:])]
        
        return [text]
    
    def _format_text_display(self, segments: List[SubtitleSegment]) -> List[SubtitleSegment]:
        """Formate le texte pour l'affichage (lignes, longueur)."""
        result = []
        
        for segment in segments:
            # Formater avec nom du locuteur si présent
            if segment.speaker and CONFIG['ENABLE_DIARIZATION']:
                display_text = f"[{segment.speaker}] {segment.text}"
            else:
                display_text = segment.text
            
            # Diviser en lignes si nécessaire
            lines = self._wrap_text(display_text, self.max_chars_per_line)
            
            # Limiter au nombre max de lignes
            if len(lines) > self.max_lines:
                lines = lines[:self.max_lines]
                lines[-1] = lines[-1].rstrip() + "..."
            
            # Rejoindre avec des sauts de ligne
            formatted_text = '\n'.join(lines)
            
            result.append(SubtitleSegment(
                start=segment.start,
                end=segment.end,
                text=formatted_text,
                speaker=segment.speaker,
                original_text=segment.original_text,
                confidence=segment.confidence
            ))
        
        return result
    
    def _wrap_text(self, text: str, max_width: int) -> List[str]:
        """Découpe le texte en lignes de longueur maximale."""
        words = text.split()
        lines = []
        current_line = []
        current_length = 0
        
        for word in words:
            word_length = len(word) + (1 if current_line else 0)  # +1 pour l'espace
            
            if current_length + word_length <= max_width:
                current_line.append(word)
                current_length += word_length
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                current_line = [word]
                current_length = len(word)
        
        if current_line:
            lines.append(' '.join(current_line))
        
        return lines
    
    def _adjust_timing(self, segments: List[SubtitleSegment]) -> List[SubtitleSegment]:
        """Ajuste le timing pour éviter les chevauchements."""
        if len(segments) <= 1:
            return segments
        
        result = []
        
        for i, segment in enumerate(segments):
            adjusted_segment = SubtitleSegment(
                start=segment.start,
                end=segment.end,
                text=segment.text,
                speaker=segment.speaker,
                original_text=segment.original_text,
                confidence=segment.confidence
            )
            
            # Éviter le chevauchement avec le segment précédent
            if i > 0 and result[-1].end > adjusted_segment.start:
                gap = 0.1  # 100ms minimum entre sous-titres
                result[-1].end = adjusted_segment.start - gap
            
            # Assurer une durée minimale
            if adjusted_segment.duration < self.min_duration:
                adjusted_segment.end = adjusted_segment.start + self.min_duration
            
            result.append(adjusted_segment)
        
        return result
    
    def _check_reading_speed(self, segments: List[SubtitleSegment]) -> List[SubtitleSegment]:
        """Vérifie et ajuste la vitesse de lecture."""
        result = []
        
        for segment in segments:
            cps = segment.char_per_second
            
            if cps > self.max_cps:
                # Étendre la durée pour respecter le CPS max
                required_duration = len(segment.text) / self.max_cps
                
                result.append(SubtitleSegment(
                    start=segment.start,
                    end=segment.start + required_duration,
                    text=segment.text,
                    speaker=segment.speaker,
                    original_text=segment.original_text,
                    confidence=segment.confidence
                ))
                
                logger.debug(f"CPS ajusté : {cps:.1f} → {self.max_cps}")
            else:
                result.append(segment)
        
        return result

# ====================================================================================
# OPTIMISATION DES COÛTS DE TRADUCTION
# ====================================================================================

class TranslationRouter:
    """Routeur intelligent pour optimiser les coûts de traduction."""
    
    def __init__(self, mistral_client: Mistral):
        self.client = mistral_client
        self.simple_patterns = [
            r'^(oui|non|si|ok|d\'accord)\.?$',
            r'^(bonjour|bonsoir|salut|au revoir|merci|pardon)\.?$',
            r'^\d+$',  # Nombres
            r'^[.!?]+$',  # Ponctuation seule
        ]
    
    def is_simple_text(self, text: str) -> bool:
        """Détermine si un texte est simple et ne nécessite pas un modèle complexe."""
        text = text.strip().lower()
        
        # Texte très court
        if len(text.split()) <= CONFIG['SIMPLE_TRANSLATION_THRESHOLD']:
            return True
        
        # Patterns simples
        for pattern in self.simple_patterns:
            if re.match(pattern, text, re.IGNORECASE):
                return True
        
        return False
    
    def translate(self, text: str, context: Optional[str] = None, 
                 glossary: Optional[TranslationGlossary] = None) -> Tuple[str, str, int]:
        """
        Traduit avec le modèle approprié.
        Retourne : (traduction, modèle_utilisé, tokens_estimés)
        """
        if not CONFIG['ENABLE_COST_OPTIMIZATION']:
            return self._translate_with_model(text, CONFIG['EXPENSIVE_MODEL'], context, glossary)
        
        if self.is_simple_text(text):
            return self._translate_with_model(text, CONFIG['CHEAP_MODEL'], None, glossary)
        else:
            return self._translate_with_model(text, CONFIG['EXPENSIVE_MODEL'], context, glossary)
    
    def _translate_with_model(self, text: str, model: str, 
                            context: Optional[str] = None,
                            glossary: Optional[TranslationGlossary] = None) -> Tuple[str, str, int]:
        """Effectue la traduction avec un modèle spécifique."""
        # Construction du prompt avec contexte
        if context:
            prompt = f"""Tu es un traducteur expert turc-français spécialisé dans les dialogues de séries TV.
            
Contexte des dialogues précédents (pour cohérence, ne pas traduire) :
{context}

Traduis ce texte en français naturel et fluide, en conservant les émotions et le ton.
Retourne UNIQUEMENT la traduction, sans commentaire.

Texte : "{text}" """
        else:
            prompt = MISTRAL_TRANSLATION_PROMPT.format(text=text)
        
        # Traduction avec retry
        for attempt in range(CONFIG['TRANSLATION_RETRY']):
            try:
                response = self.client.chat.completions.create(
                    model=model,
                    messages=[{
                        "role": "user",
                        "content": prompt
                    }],
                    temperature=0.3,
                    max_tokens=min(len(text) * 3, 2000),
                    timeout=30
                )
                
                translation = response.choices[0].message.content.strip()
                
                # Appliquer le glossaire si disponible
                if glossary and translation:
                    translation = glossary.apply_to_text(translation)
                
                # Estimation des tokens (approximative)
                tokens = len(prompt.split()) + len(translation.split())
                
                return translation, model, tokens
                
            except Exception as e:
                if "rate_limit" in str(e).lower():
                    wait_time = CONFIG['TRANSLATION_BACKOFF'] * (2 ** attempt) + 5
                    logger.warning(f"Rate limit sur {model}, attente {wait_time}s...")
                    time.sleep(wait_time)
                elif attempt < CONFIG['TRANSLATION_RETRY'] - 1:
                    time.sleep(CONFIG['TRANSLATION_BACKOFF'] * (attempt + 1))
        
        logger.error(f"Échec traduction avec {model}")
        return f"[TR_ERR] {text}", model, 0

# ====================================================================================
# TÉLÉCHARGEMENT (inchangé de la Phase 1)
# ====================================================================================

def fetch_playlist_info(playlist_url: str) -> List[Dict[str, str]]:
    """Récupération des informations de la playlist."""
    logger.info("Récupération des informations de la playlist...")
    
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--no-warnings",
        "--encoding", "utf-8",
        "--no-check-certificates",
        "--socket-timeout", "30",
        "-J",
        playlist_url
    ]
    
    cookies_path = Path(CONFIG['COOKIES_FILE'])
    if CONFIG['USE_COOKIES'] and cookies_path.exists():
        cmd.extend(["--cookies", str(cookies_path)])
        logger.info("Utilisation des cookies YouTube")
    
    try:
        result = subprocess.run(
            cmd, 
            capture_output=True, 
            text=True,
            check=True, 
            encoding='utf-8',
            errors='replace',
            timeout=300
        )
        
        playlist_data = json.loads(result.stdout)
        entries = playlist_data.get('entries', [])
        
        videos = []
        for entry in entries:
            if entry and entry.get('id'):
                video_id = entry['id']
                title = clean_filename(entry.get('title', f'Video_{video_id}'))
                duration = entry.get('duration', 0)
                
                videos.append({
                    'id': video_id,
                    'title': title,
                    'url': f"https://www.youtube.com/watch?v={video_id}",
                    'duration': str(duration) if duration else "0"
                })
        
        if CONFIG['MAX_EPISODES'] and len(videos) > CONFIG['MAX_EPISODES']:
            videos = videos[:CONFIG['MAX_EPISODES']]
            logger.info(f"Limité à {CONFIG['MAX_EPISODES']} épisodes")
        
        logger.info(f"✅ {len(videos)} épisodes trouvés dans la playlist")
        return videos
        
    except Exception as e:
        logger.error(f"Erreur récupération playlist: {e}")
        return []

def download_audio_improved(video_info: Dict[str, str], audio_dir: Path, 
                          state_manager: StateManager, max_retries: int = 3) -> Optional[Path]:
    """Téléchargement audio avec gestion d'état."""
    video_id = video_info['id']
    output_path = audio_dir / f"{video_id}.wav"
    
    # Vérifier l'état
    video_data = state_manager.get_video_data(video_id)
    if video_data.get('audio_path') and Path(video_data['audio_path']).exists():
        logger.info(f"Audio déjà téléchargé pour {video_info['title'][:30]}...")
        return Path(video_data['audio_path'])
    
    # Marquer comme en cours de téléchargement
    state_manager.update_video_status(video_id, ProcessingStatus.DOWNLOADING, {
        'title': video_info['title'],
        'duration': video_info.get('duration', '0')
    })
    
    temp_path = audio_dir / f"{video_id}_temp"
    
    for attempt in range(max_retries):
        try:
            cmd = [
                "yt-dlp",
                "-x",
                "--audio-format", "wav",
                "--audio-quality", "0",
                "--no-playlist",
                "--no-warnings",
                "--quiet",
                "--progress",
                "--no-check-certificates",
                "--socket-timeout", "60",
                "--retries", "5",
                "--fragment-retries", "5",
                "--concurrent-fragments", "3",
                "-o", str(temp_path) + ".%(ext)s",
            ]
            
            # Options anti-détection
            cmd.extend([
                "--user-agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "--referer", "https://www.youtube.com/",
                "--add-header", "Accept-Language:en-US,en;q=0.9",
            ])
            
            # Options pour contourner PO Token
            cmd.extend([
                "--extractor-args", "youtube:player_client=android,web",
                "--extractor-args", "youtube:player_skip=webpage,configs,js",
            ])
            
            # Cookies si disponibles
            cookies_path = Path(CONFIG['COOKIES_FILE'])
            if CONFIG['USE_COOKIES'] and cookies_path.exists():
                cmd.extend(["--cookies", str(cookies_path)])
            
            cmd.extend([
                "--format", "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
                video_info['url']
            ])
            
            # Délai entre tentatives
            if attempt > 0:
                delay = 10 + (attempt * 5)
                logger.info(f"Attente {delay}s avant nouvelle tentative...")
                time.sleep(delay)
            
            # Timeout adaptatif
            timeout = CONFIG['DOWNLOAD_TIMEOUT']
            if video_info.get('duration', '').isdigit():
                duration_seconds = int(video_info['duration'])
                timeout = max(timeout, duration_seconds * 3)
            
            # Exécution
            logger.info(f"Téléchargement: {video_info['title'][:30]}... (tentative {attempt + 1}/{max_retries})")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            
            # Vérification du résultat
            wav_path = temp_path.with_suffix('.wav')
            possible_files = list(audio_dir.glob(f"{video_id}_temp.*"))
            
            if wav_path.exists():
                wav_path.rename(output_path)
                file_size_mb = output_path.stat().st_size / (1024 * 1024)
                logger.info(f"✅ Téléchargé: {video_info['title'][:30]}... ({file_size_mb:.1f} MB)")
                
                # Mise à jour de l'état
                state_manager.update_video_status(video_id, ProcessingStatus.DOWNLOADED, {
                    'audio_path': str(output_path),
                    'audio_size_mb': file_size_mb
                })
                return output_path
                
            elif possible_files:
                # Conversion nécessaire
                logger.info(f"Conversion audio nécessaire...")
                source_file = possible_files[0]
                
                try:
                    ffmpeg_cmd = [
                        "ffmpeg", "-i", str(source_file),
                        "-ar", "16000", "-ac", "1", "-f", "wav",
                        str(output_path), "-y"
                    ]
                    
                    subprocess.run(ffmpeg_cmd, check=True, capture_output=True)
                    source_file.unlink()
                    
                    if output_path.exists():
                        file_size_mb = output_path.stat().st_size / 1024 / 1024
                        logger.info(f"✅ Converti ({file_size_mb:.1f} MB)")
                        
                        state_manager.update_video_status(video_id, ProcessingStatus.DOWNLOADED, {
                            'audio_path': str(output_path),
                            'audio_size_mb': file_size_mb
                        })
                        return output_path
                        
                except Exception as e:
                    logger.error(f"Erreur conversion: {e}")
            
            # Analyse des erreurs
            if result.stderr:
                if "Sign in to confirm" in result.stderr:
                    logger.error("YouTube demande une connexion (PO Token)")
                elif "HTTP Error 429" in result.stderr:
                    logger.error("Rate limit atteint")
                
        except subprocess.TimeoutExpired:
            logger.error(f"Timeout téléchargement")
        except Exception as e:
            logger.error(f"Erreur téléchargement: {str(e)[:200]}")
        
        # Nettoyage
        for partial in audio_dir.glob(f"{video_id}_temp*"):
            try:
                partial.unlink()
            except:
                pass
    
    # Échec après toutes les tentatives
    state_manager.update_video_status(video_id, ProcessingStatus.FAILED, {
        'error': 'Download failed after all retries'
    })
    return None

# ====================================================================================
# TRANSCRIPTION AMÉLIORÉE
# ====================================================================================

def transcribe_audio_with_diarization(audio_path: Path, video_info: Dict[str, str], 
                                     models: Dict, state_manager: StateManager) -> Optional[List[SubtitleSegment]]:
    """Transcription avec WhisperX et diarisation optionnelle."""
    video_id = video_info['id']
    
    # Vérifier si déjà transcrit
    video_data = state_manager.get_video_data(video_id)
    if video_data.get('subtitle_segments'):
        logger.info(f"Déjà transcrit et diarisé: {video_info['title'][:30]}...")
        # Reconstruire les objets SubtitleSegment
        segments = []
        for seg_data in video_data['subtitle_segments']:
            segments.append(SubtitleSegment(**seg_data))
        return segments
    
    # Phase 1 : Analyse VAD
    state_manager.update_video_status(video_id, ProcessingStatus.ANALYZING)
    vad_result = analyze_audio_with_vad(audio_path, models)
    
    if not vad_result['has_speech']:
        logger.warning(f"Aucune parole détectée dans {video_info['title'][:30]}")
        state_manager.update_video_status(video_id, ProcessingStatus.SKIPPED, {
            'reason': 'No speech detected',
            'vad_result': vad_result
        })
        return None
    
    # Phase 2 : Transcription
    state_manager.update_video_status(video_id, ProcessingStatus.TRANSCRIBING)
    
    try:
        logger.info(f"Transcription: {video_info['title'][:30]}...")
        
        # Chargement audio
        audio = whisperx.load_audio(str(audio_path))
        
        # Transcription
        try:
            result = models['whisper'].transcribe(
                audio,
                batch_size=CONFIG['BATCH_SIZE'],
                task="transcribe",
                chunk_length=30,
                print_progress=False
            )
            if 'language' not in result:
                result['language'] = CONFIG['LANGUAGE_CODE']
        except TypeError:
            result = models['whisper'].transcribe(
                audio,
                batch_size=CONFIG['BATCH_SIZE'],
                language=CONFIG['LANGUAGE_CODE'],
                task="transcribe",
                chunk_length=30,
                print_progress=False
            )
        
        if not result.get('segments'):
            logger.warning("Aucun segment trouvé")
            state_manager.update_video_status(video_id, ProcessingStatus.FAILED, {
                'error': 'No segments found'
            })
            return None
        
        # Alignement
        try:
            aligned = whisperx.align(
                result["segments"],
                models['align'],
                models['align_meta'],
                audio,
                "cuda",
                return_char_alignments=False
            )
            segments = aligned.get('segments', result['segments'])
        except Exception as e:
            logger.warning(f"Alignement échoué: {e}")
            segments = result['segments']
        
        # Phase 3 : Diarisation (optionnelle)
        if CONFIG['ENABLE_DIARIZATION']:
            state_manager.update_video_status(video_id, ProcessingStatus.DIARIZING)
            
            diarization_result = diarize_audio(audio_path, models)
            
            if diarization_result:
                # Assigner les locuteurs aux segments
                try:
                    segments_with_speakers = whisperx.assign_word_speakers(
                        segments, diarization_result['diarization']
                    )
                    segments = segments_with_speakers
                    
                    state_manager.update_video_status(video_id, ProcessingStatus.DIARIZED, {
                        'num_speakers': diarization_result['num_speakers'],
                        'speakers': diarization_result['speakers']
                    })
                    logger.info(f"✅ Diarisation: {diarization_result['num_speakers']} locuteurs")
                except Exception as e:
                    logger.warning(f"Échec assignation locuteurs: {e}")
        
        # Conversion en SubtitleSegment
        subtitle_segments = []
        for seg in segments:
            subtitle_segments.append(SubtitleSegment(
                start=seg.get('start', 0),
                end=seg.get('end', seg.get('start', 0) + 2),
                text=seg.get('text', '').strip(),
                speaker=seg.get('speaker'),
                confidence=seg.get('confidence', 1.0)
            ))
        
        # Sauvegarde dans l'état
        state_manager.update_video_status(video_id, ProcessingStatus.TRANSCRIBED, {
            'segments_count': len(subtitle_segments),
            'detected_language': result.get('language', CONFIG['LANGUAGE_CODE']),
            'subtitle_segments': [asdict(s) for s in subtitle_segments],
            'has_diarization': CONFIG['ENABLE_DIARIZATION'] and any(s.speaker for s in subtitle_segments)
        })
        
        return subtitle_segments
        
    except Exception as e:
        logger.error(f"Erreur transcription: {e}")
        state_manager.update_video_status(video_id, ProcessingStatus.FAILED, {
            'error': f'Transcription error: {str(e)[:200]}'
        })
        return None
    finally:
        # Libération mémoire
        if 'audio' in locals():
            del audio
        gc.collect()
        torch.cuda.empty_cache()

# ====================================================================================
# TRADUCTION AMÉLIORÉE
# ====================================================================================

def translate_segments_with_context(segments: List[SubtitleSegment], video_info: Dict[str, str],
                                  router: TranslationRouter, state_manager: StateManager) -> List[SubtitleSegment]:
    """Traduit les segments avec contexte et optimisation des coûts."""
    video_id = video_info['id']
    
    # Vérifier si déjà traduit
    video_data = state_manager.get_video_data(video_id)
    if video_data.get('translated_segments'):
        logger.info(f"Déjà traduit: {video_info['title'][:30]}...")
        # Reconstruire les objets
        translated = []
        for seg_data in video_data['translated_segments']:
            translated.append(SubtitleSegment(**seg_data))
        return translated
    
    # Marquer comme en cours
    state_manager.update_video_status(video_id, ProcessingStatus.TRANSLATING)
    
    logger.info(f"Traduction de {len(segments)} segments avec contexte...")
    
    # Initialisation
    context = TranslationContext(CONFIG['TRANSLATION_CONTEXT_SIZE'])
    glossary = TranslationGlossary(CONFIG.get('GLOSSARY_FILE'))
    
    translated_segments = []
    total_tokens = 0
    model_usage = {'cheap': 0, 'expensive': 0}
    
    # Traduction avec contexte
    with ThreadPoolExecutor(max_workers=CONFIG['PARALLEL_TRANSLATIONS']) as executor:
        futures = []
        
        for i, segment in enumerate(segments):
            if not segment.text or len(segment.text.strip()) < 2:
                translated_segments.append(segment)
                continue
            
            # Obtenir le contexte
            context_prompt = context.get_context_prompt(segment.text)
            
            # Pause anti rate-limit
            if i > 0 and i % 10 == 0:
                time.sleep(1)
            
            # Soumettre la traduction
            future = executor.submit(
                router.translate,
                segment.text,
                context_prompt,
                glossary
            )
            futures.append((future, segment, i))
            
            # Ajouter au contexte (version originale pour l'instant)
            context.add_segment(segment)
        
        # Collecter les résultats dans l'ordre
        for future, segment, idx in tqdm(futures, desc="Traduction", leave=False):
            try:
                translation, model_used, tokens = future.result(timeout=60)
                
                # Créer le segment traduit
                translated_seg = SubtitleSegment(
                    start=segment.start,
                    end=segment.end,
                    text=translation,
                    speaker=segment.speaker,
                    original_text=segment.text,
                    confidence=segment.confidence
                )
                
                translated_segments.append(translated_seg)
                
                # Statistiques
                total_tokens += tokens
                if 'small' in model_used or 'cheap' in model_used:
                    model_usage['cheap'] += 1
                else:
                    model_usage['expensive'] += 1
                
                # Mettre à jour le contexte avec la traduction
                context.history[idx] = translated_seg
                
            except Exception as e:
                logger.warning(f"Erreur traduction segment: {e}")
                translated_segments.append(segment)
    
    # Estimation des coûts (très approximative)
    estimated_cost = (model_usage['cheap'] * 0.0001 + model_usage['expensive'] * 0.001) * total_tokens / 1000
    
    # Mise à jour de l'état
    state_manager.update_video_status(video_id, ProcessingStatus.TRANSLATED, {
        'translated_segments': [asdict(s) for s in translated_segments],
        'translation_stats': {
            'total_tokens': total_tokens,
            'cheap_model_usage': model_usage['cheap'],
            'expensive_model_usage': model_usage['expensive']
        }
    })
    
    state_manager.update_cost_tracking(total_tokens, 'mixed', estimated_cost)
    
    logger.info(f"✅ Traduction terminée - Tokens: {total_tokens}, "
               f"Modèles: {model_usage['cheap']} simple, {model_usage['expensive']} complexe")
    
    return translated_segments

# ====================================================================================
# SAUVEGARDE SRT AMÉLIORÉE
# ====================================================================================

def save_srt_professional(segments: List[SubtitleSegment], output_path: Path, 
                         video_info: Dict[str, str], state_manager: StateManager) -> bool:
    """Sauvegarde au format SRT avec post-traitement professionnel."""
    video_id = video_info['id']
    
    # Post-traitement
    state_manager.update_video_status(video_id, ProcessingStatus.POST_PROCESSING)
    
    post_processor = SubtitlePostProcessor(CONFIG)
    processed_segments = post_processor.process_segments(segments)
    
    try:
        with open(output_path, 'w', encoding='utf-8-sig') as f:
            for i, seg in enumerate(processed_segments, 1):
                start = format_srt_timestamp(seg.start)
                end = format_srt_timestamp(seg.end)
                
                f.write(f"{i}\n")
                f.write(f"{start} --> {end}\n")
                f.write(f"{seg.text}\n\n")
        
        file_size_kb = output_path.stat().st_size / 1024
        logger.info(f"✅ SRT sauvegardé: {output_path.name} ({file_size_kb:.1f} KB)")
        
        # Statistiques de qualité
        quality_stats = {
            'avg_cps': statistics.mean(s.char_per_second for s in processed_segments),
            'max_cps': max(s.char_per_second for s in processed_segments),
            'avg_duration': statistics.mean(s.duration for s in processed_segments),
            'total_segments': len(processed_segments),
            'segments_with_speaker': sum(1 for s in processed_segments if s.speaker)
        }
        
        # Marquer comme complété
        state_manager.update_video_status(video_id, ProcessingStatus.COMPLETED, {
            'srt_path': str(output_path),
            'srt_size_kb': file_size_kb,
            'completed_at': datetime.now().isoformat(),
            'quality_stats': quality_stats
        })
        
        # Mise à jour des statistiques globales
        state_manager.state['statistics']['total_segments'] += len(processed_segments)
        if any(s.speaker for s in processed_segments):
            state_manager.state['statistics']['total_speakers_detected'] += len(
                set(s.speaker for s in processed_segments if s.speaker)
            )
        
        return True
        
    except Exception as e:
        logger.error(f"Erreur sauvegarde SRT: {e}")
        state_manager.update_video_status(video_id, ProcessingStatus.FAILED, {
            'error': f'SRT save error: {str(e)[:200]}'
        })
        return False

# ====================================================================================
# PROCESSEUR PRINCIPAL AMÉLIORÉ
# ====================================================================================

def process_video_phase2(video_info: Dict[str, str], models: Dict, 
                        audio_dir: Path, srt_dir: Path, 
                        router: TranslationRouter, state_manager: StateManager) -> bool:
    """Traite une vidéo complète avec toutes les améliorations Phase 2."""
    video_id = video_info['id']
    
    # Vérifier si déjà traité
    if not state_manager.should_process_video(video_id):
        status = state_manager.get_video_status(video_id)
        logger.info(f"Vidéo {video_info['title'][:30]}... déjà en statut: {status.value}")
        return status == ProcessingStatus.COMPLETED
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Traitement Phase 2: {video_info['title']}")
    logger.info(f"ID: {video_id}")
    logger.info(f"{'='*60}")
    
    try:
        # 1. Téléchargement
        audio_path = download_audio_improved(video_info, audio_dir, state_manager)
        if not audio_path:
            return False
        
        # 2. Transcription avec diarisation
        segments = transcribe_audio_with_diarization(audio_path, video_info, models, state_manager)
        if not segments:
            return False
        
        # 3. Traduction avec contexte et optimisation
        translated_segments = translate_segments_with_context(
            segments, video_info, router, state_manager
        )
        if not translated_segments:
            return False
        
        # 4. Sauvegarde SRT avec post-traitement
        srt_path = srt_dir / f"{video_info['title']}.srt"
        success = save_srt_professional(translated_segments, srt_path, video_info, state_manager)
        
        # 5. Nettoyage (optionnel)
        if success and audio_path.exists():
            try:
                audio_path.unlink()
                logger.debug("Audio temporaire supprimé")
            except:
                pass
        
        return success
        
    except Exception as e:
        logger.error(f"Erreur traitement vidéo {video_id}: {e}")
        state_manager.update_video_status(video_id, ProcessingStatus.FAILED, {
            'error': f'Processing error: {str(e)[:200]}'
        })
        return False

# ====================================================================================
# UTILITAIRES
# ====================================================================================

def clean_filename(filename: str, max_length: int = 200) -> str:
    """Nettoie les noms de fichiers."""
    if not filename:
        return "untitled"
    
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(filename))
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    cleaned = cleaned.encode('utf-8', errors='ignore').decode('utf-8')
    
    if len(cleaned) > max_length:
        name, ext = os.path.splitext(cleaned)
        cleaned = name[:max_length - len(ext) - 3] + '...' + ext
    
    return cleaned or "untitled"

def format_srt_timestamp(seconds: float) -> str:
    """Format SRT avec validation."""
    seconds = max(0.0, float(seconds))
    millis = int((seconds % 1) * 1000)
    total_seconds = int(seconds)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    secs = total_seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def check_environment():
    """Vérifie l'environnement et affiche les informations système."""
    logger.info("=" * 80)
    logger.info("🔍 VÉRIFICATION DE L'ENVIRONNEMENT - PHASE 2")
    logger.info("=" * 80)
    
    # Python version
    logger.info(f"Python: {sys.version.split()[0]}")
    
    # GPU/CUDA check
    try:
        if torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
            vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            logger.info(f"GPU: {gpu_name} ({vram_gb:.1f} GB VRAM)")
            logger.info(f"CUDA: {torch.version.cuda}")
        else:
            logger.warning("GPU CUDA non disponible")
    except Exception as e:
        logger.error(f"Erreur détection GPU : {e}")
    
    # Vérification des fonctionnalités Phase 2
    logger.info("\n📋 Fonctionnalités Phase 2:")
    logger.info(f"   Diarisation: {'✓' if CONFIG['ENABLE_DIARIZATION'] else '✗'}")
    logger.info(f"   Optimisation coûts: {'✓' if CONFIG['ENABLE_COST_OPTIMIZATION'] else '✗'}")
    logger.info(f"   Glossaire: {'✓' if CONFIG['ENABLE_GLOSSARY'] else '✗'}")
    logger.info(f"   Contexte traduction: {CONFIG['TRANSLATION_CONTEXT_SIZE']} segments")
    
    # Vérification des clés API
    if not CONFIG['MISTRAL_API_KEY']:
        logger.error("MISTRAL_API_KEY non définie!")
        return False
    
    if not CONFIG['HUGGINGFACE_TOKEN'] and CONFIG['ENABLE_DIARIZATION']:
        logger.error("HUGGINGFACE_TOKEN requis pour la diarisation!")
        return False
    
    # Vérification ffmpeg
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        logger.info("FFmpeg: ✓ Disponible")
    except:
        logger.error("FFmpeg non trouvé!")
        return False
    
    logger.info("=" * 80)
    return True

def detect_gpu_and_optimize():
    """Détection du GPU et optimisation des paramètres."""
    try:
        if not torch.cuda.is_available():
            logger.error("CUDA non disponible")
            return False
        
        gpu_name = torch.cuda.get_device_name(0)
        vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        
        # Détection B200
        if "B200" in gpu_name or vram_gb > 170:
            logger.info("🔥 GPU B200 détecté - Configuration MAXIMALE")
            CONFIG['BATCH_SIZE'] = 64
            CONFIG['EPISODE_BATCH_SIZE'] = 20
            CONFIG['PARALLEL_TRANSLATIONS'] = 16
            
            # Optimisations PyTorch
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True
            torch.backends.cudnn.benchmark = True
        elif vram_gb >= 80:
            CONFIG['BATCH_SIZE'] = 32
            logger.info("GPU haute performance détecté")
        elif vram_gb >= 20:
            CONFIG['BATCH_SIZE'] = 16
            logger.info("GPU standard détecté")
        else:
            CONFIG['BATCH_SIZE'] = 8
            logger.info("GPU entrée de gamme détecté")
        
        logger.info(f"Configuration: BATCH_SIZE={CONFIG['BATCH_SIZE']}")
        return True
        
    except Exception as e:
        logger.error(f"Erreur détection GPU : {e}")
        return False

# ====================================================================================
# FONCTION PRINCIPALE
# ====================================================================================

def main():
    """Fonction principale Phase 2."""
    logger.info("="*80)
    logger.info("🔥 EMANET SUBTITLES - PHASE 2 - QUALITÉ PROFESSIONNELLE")
    logger.info("="*80)
    logger.info(f"📁 Logs: {log_file_path}")
    
    # Vérification environnement
    if not check_environment():
        logger.error("Environnement non valide")
        return
    
    # Détection GPU
    if not detect_gpu_and_optimize():
        logger.error("GPU non disponible")
        return
    
    # Initialisation du gestionnaire d'état
    state_manager = StateManager(CONFIG['STATE_FILE'])
    
    # Création des dossiers
    output_dir = Path(CONFIG['OUTPUT_DIR'])
    audio_dir = output_dir / "audio"
    srt_dir = output_dir / "subtitles_fr"
    
    for dir_path in [audio_dir, srt_dir]:
        dir_path.mkdir(parents=True, exist_ok=True)
    
    # Vérification cookies
    cookies_path = Path(CONFIG['COOKIES_FILE'])
    if CONFIG['USE_COOKIES'] and not cookies_path.exists():
        logger.warning(f"Fichier cookies non trouvé: {cookies_path}")
        logger.warning("Les téléchargements pourraient échouer sans cookies")
    
    # Chargement des modèles
    logger.info("\n🚀 Chargement des modèles...")
    models = {}
    
    try:
        # WhisperX
        logger.info("Chargement Whisper...")
        try:
            whisper_model = whisperx.load_model(
                CONFIG['WHISPER_MODEL'],
                "cuda",
                compute_type=CONFIG['COMPUTE_TYPE']
            )
        except TypeError:
            whisper_model = whisperx.load_model(
                CONFIG['WHISPER_MODEL'],
                "cuda",
                compute_type=CONFIG['COMPUTE_TYPE'],
                language=CONFIG['LANGUAGE_CODE']
            )
        models['whisper'] = whisper_model
        
        # Alignement
        logger.info("Chargement modèle d'alignement...")
        os.environ['HF_TOKEN'] = CONFIG['HUGGINGFACE_TOKEN']
        align_model, align_metadata = whisperx.load_align_model(
            language_code=CONFIG['LANGUAGE_CODE'],
            device="cuda"
        )
        models['align'] = align_model
        models['align_meta'] = align_metadata
        
        logger.info("✅ Modèles de base chargés")
        
    except Exception as e:
        logger.error(f"Erreur chargement modèles: {e}")
        return
    
    # Initialisation routeur de traduction
    try:
        mistral_client = Mistral(api_key=CONFIG['MISTRAL_API_KEY'])
        router = TranslationRouter(mistral_client)
        logger.info("✅ Routeur de traduction initialisé")
    except Exception as e:
        logger.error(f"Erreur Mistral: {e}")
        return
    
    # Récupération playlist
    logger.info("\n🎬 Récupération de la playlist...")
    videos = fetch_playlist_info(CONFIG['PLAYLIST_URL'])
    if not videos:
        logger.error("Aucune vidéo trouvée")
        return
    
    # Mise à jour des statistiques
    state_manager.state['statistics']['total'] = len(videos)
    state_manager.save()
    
    # Affichage des statistiques actuelles
    stats = state_manager.get_statistics()
    logger.info(f"\n📊 Statistiques actuelles:")
    logger.info(f"   Total: {stats.get('total', 0)}")
    logger.info(f"   Complétés: {stats.get('completed', 0)}")
    logger.info(f"   Avec diarisation: {stats.get('with_diarization', 0)}")
    logger.info(f"   Tokens utilisés: {stats.get('total_tokens', 0):,}")
    logger.info(f"   Coût estimé: ${stats.get('estimated_cost_usd', 0):.2f}")
    
    # Traitement des vidéos
    logger.info(f"\n🎯 Traitement de {len(videos)} vidéos...")
    
    for i, video in enumerate(videos, 1):
        logger.info(f"\n[{i}/{len(videos)}] {video['title']}")
        
        try:
            success = process_video_phase2(video, models, audio_dir, srt_dir, 
                                         router, state_manager)
            
            if success:
                logger.info(f"✅ Succès pour {video['title'][:30]}...")
            else:
                logger.warning(f"❌ Échec pour {video['title'][:30]}...")
            
            # Pause entre vidéos
            if i < len(videos):
                time.sleep(5)
                
        except KeyboardInterrupt:
            logger.warning("Interruption utilisateur")
            break
        except Exception as e:
            logger.error(f"Erreur inattendue: {e}")
            continue
    
    # Résumé final
    final_stats = state_manager.get_statistics()
    logger.info(f"\n{'='*80}")
    logger.info("🎉 TRAITEMENT TERMINÉ - PHASE 2")
    logger.info(f"{'='*80}")
    logger.info(f"📊 Résultats finaux:")
    logger.info(f"   Total traité: {final_stats.get('total', 0)}")
    logger.info(f"   ✅ Succès: {final_stats.get('completed', 0)}")
    logger.info(f"   🎭 Avec diarisation: {final_stats.get('with_diarization', 0)}")
    logger.info(f"   ❌ Échecs: {final_stats.get('failed', 0)}")
    logger.info(f"   ⏭️ Ignorés: {final_stats.get('skipped', 0)}")
    logger.info(f"\n💰 Coûts:")
    logger.info(f"   Tokens totaux: {final_stats.get('total_tokens', 0):,}")
    logger.info(f"   Tokens économiques: {final_stats.get('cheap_model_tokens', 0):,}")
    logger.info(f"   Tokens premium: {final_stats.get('expensive_model_tokens', 0):,}")
    logger.info(f"   Coût estimé: ${final_stats.get('estimated_cost_usd', 0):.2f}")
    logger.info(f"\n📁 Sous-titres: {srt_dir}")
    logger.info(f"📁 État: {state_manager.state_file}")
    
    # Création archive si demandé
    if final_stats.get('completed', 0) > 0:
        try:
            archive_name = f"subtitles_phase2_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            archive_path = output_dir / archive_name
            shutil.make_archive(str(archive_path), 'zip', srt_dir)
            archive_size_mb = archive_path.with_suffix('.zip').stat().st_size / (1024*1024)
            logger.info(f"\n📦 Archive créée: {archive_path}.zip ({archive_size_mb:.1f} MB)")
        except Exception as e:
            logger.error(f"Impossible de créer l'archive: {e}")

def signal_handler(signum, frame):
    """Gestion propre de l'interruption."""
    logger.warning("\n⚠️ Interruption détectée, sauvegarde de l'état...")
    sys.exit(0)

if __name__ == "__main__":
    # Gestion des signaux
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        main()
    except Exception as e:
        logger.critical(f"Erreur fatale: {e}", exc_info=True)
        sys.exit(1)
