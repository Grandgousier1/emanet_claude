#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Analyseur de qualité des sous-titres générés
Vérifie le respect des standards professionnels
"""

import re
import sys
import json
import statistics
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from collections import Counter

@dataclass
class SubtitleBlock:
    """Représente un bloc de sous-titre."""
    index: int
    start_time: str
    end_time: str
    text: str
    start_seconds: float
    end_seconds: float
    
    @property
    def duration(self) -> float:
        return self.end_seconds - self.start_seconds
    
    @property
    def char_count(self) -> int:
        # Compte sans les tags de locuteur
        text = re.sub(r'\[SPEAKER_\d+\]', '', self.text).strip()
        return len(text)
    
    @property
    def chars_per_second(self) -> float:
        if self.duration <= 0:
            return 0
        return self.char_count / self.duration
    
    @property
    def line_count(self) -> int:
        return len(self.text.strip().split('\n'))
    
    @property
    def has_speaker(self) -> bool:
        return bool(re.search(r'\[SPEAKER_\d+\]', self.text))

def parse_srt_time(time_str: str) -> float:
    """Convertit un timestamp SRT en secondes."""
    hours, minutes, seconds = time_str.replace(',', '.').split(':')
    return float(hours) * 3600 + float(minutes) * 60 + float(seconds)

def parse_srt_file(file_path: Path) -> List[SubtitleBlock]:
    """Parse un fichier SRT."""
    blocks = []
    
    with open(file_path, 'r', encoding='utf-8-sig') as f:
        content = f.read().strip()
    
    # Diviser en blocs
    raw_blocks = content.split('\n\n')
    
    for raw_block in raw_blocks:
        if not raw_block.strip():
            continue
        
        lines = raw_block.strip().split('\n')
        if len(lines) < 3:
            continue
        
        try:
            # Index
            index = int(lines[0])
            
            # Timing
            timing_match = re.match(
                r'(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})',
                lines[1]
            )
            if not timing_match:
                continue
            
            start_time = timing_match.group(1)
            end_time = timing_match.group(2)
            
            # Texte
            text = '\n'.join(lines[2:])
            
            # Créer le bloc
            block = SubtitleBlock(
                index=index,
                start_time=start_time,
                end_time=end_time,
                text=text,
                start_seconds=parse_srt_time(start_time),
                end_seconds=parse_srt_time(end_time)
            )
            
            blocks.append(block)
            
        except Exception as e:
            print(f"⚠️ Erreur parsing bloc: {e}")
            continue
    
    return blocks

def analyze_timing_issues(blocks: List[SubtitleBlock]) -> Dict[str, any]:
    """Analyse les problèmes de timing."""
    issues = {
        'overlaps': [],
        'too_short': [],
        'too_long': [],
        'large_gaps': []
    }
    
    MIN_DURATION = 0.5
    MAX_DURATION = 7.0
    MAX_GAP = 10.0
    
    for i, block in enumerate(blocks):
        # Durée trop courte
        if block.duration < MIN_DURATION:
            issues['too_short'].append({
                'index': block.index,
                'duration': block.duration,
                'text': block.text[:50]
            })
        
        # Durée trop longue
        if block.duration > MAX_DURATION:
            issues['too_long'].append({
                'index': block.index,
                'duration': block.duration,
                'text': block.text[:50]
            })
        
        # Chevauchements et gaps
        if i > 0:
            prev_block = blocks[i-1]
            gap = block.start_seconds - prev_block.end_seconds
            
            if gap < 0:
                issues['overlaps'].append({
                    'blocks': (prev_block.index, block.index),
                    'overlap': -gap
                })
            elif gap > MAX_GAP:
                issues['large_gaps'].append({
                    'blocks': (prev_block.index, block.index),
                    'gap': gap
                })
    
    return issues

def analyze_reading_speed(blocks: List[SubtitleBlock]) -> Dict[str, any]:
    """Analyse la vitesse de lecture."""
    MAX_CPS = 20.0
    
    cps_values = [b.chars_per_second for b in blocks if b.duration > 0]
    
    issues = {
        'too_fast': [],
        'statistics': {
            'avg_cps': statistics.mean(cps_values) if cps_values else 0,
            'max_cps': max(cps_values) if cps_values else 0,
            'min_cps': min(cps_values) if cps_values else 0,
            'median_cps': statistics.median(cps_values) if cps_values else 0
        }
    }
    
    for block in blocks:
        if block.chars_per_second > MAX_CPS:
            issues['too_fast'].append({
                'index': block.index,
                'cps': block.chars_per_second,
                'duration': block.duration,
                'chars': block.char_count,
                'text': block.text[:50]
            })
    
    return issues

def analyze_formatting(blocks: List[SubtitleBlock]) -> Dict[str, any]:
    """Analyse le formatage des sous-titres."""
    MAX_CHARS_PER_LINE = 42
    MAX_LINES = 2
    
    issues = {
        'long_lines': [],
        'too_many_lines': [],
        'statistics': {
            'total_blocks': len(blocks),
            'blocks_with_speaker': sum(1 for b in blocks if b.has_speaker),
            'avg_lines': statistics.mean(b.line_count for b in blocks) if blocks else 0
        }
    }
    
    for block in blocks:
        lines = block.text.strip().split('\n')
        
        # Trop de lignes
        if len(lines) > MAX_LINES:
            issues['too_many_lines'].append({
                'index': block.index,
                'line_count': len(lines),
                'text': block.text[:50]
            })
        
        # Lignes trop longues
        for i, line in enumerate(lines):
            # Retirer les tags de locuteur pour le comptage
            clean_line = re.sub(r'\[SPEAKER_\d+\]', '', line).strip()
            if len(clean_line) > MAX_CHARS_PER_LINE:
                issues['long_lines'].append({
                    'index': block.index,
                    'line_num': i + 1,
                    'length': len(clean_line),
                    'text': clean_line[:50]
                })
    
    return issues

def analyze_speakers(blocks: List[SubtitleBlock]) -> Dict[str, any]:
    """Analyse la diarisation des locuteurs."""
    speaker_pattern = re.compile(r'\[SPEAKER_(\d+)\]')
    
    speakers = []
    speaker_times = {}
    
    for block in blocks:
        match = speaker_pattern.search(block.text)
        if match:
            speaker = f"SPEAKER_{match.group(1)}"
            speakers.append(speaker)
            
            if speaker not in speaker_times:
                speaker_times[speaker] = 0
            speaker_times[speaker] += block.duration
    
    speaker_counts = Counter(speakers)
    
    return {
        'num_speakers': len(speaker_counts),
        'speaker_distribution': dict(speaker_counts),
        'speaker_time': {k: round(v, 1) for k, v in speaker_times.items()},
        'percentage_with_speaker': (len(speakers) / len(blocks) * 100) if blocks else 0
    }

def analyze_translation_quality(blocks: List[SubtitleBlock]) -> Dict[str, any]:
    """Analyse basique de la qualité de traduction."""
    issues = {
        'untranslated': [],
        'errors': [],
        'statistics': {}
    }
    
    # Patterns d'erreurs
    error_patterns = [
        (r'\[TR_ERR\]', 'translation_error'),
        (r'\[ERREUR\]', 'error_marker'),
        (r'^\s*$', 'empty_translation')
    ]
    
    # Détection de texte non traduit (heuristique simple)
    turkish_words = ['ve', 'bir', 'bu', 'ne', 'için', 'var', 'ben', 'sen']
    
    for block in blocks:
        text = re.sub(r'\[SPEAKER_\d+\]', '', block.text).strip().lower()
        
        # Vérifier les patterns d'erreur
        for pattern, error_type in error_patterns:
            if re.search(pattern, block.text):
                issues['errors'].append({
                    'index': block.index,
                    'type': error_type,
                    'text': block.text[:50]
                })
        
        # Détection basique de texte turc
        words = text.split()
        turkish_count = sum(1 for w in words if w in turkish_words)
        if len(words) > 5 and turkish_count / len(words) > 0.3:
            issues['untranslated'].append({
                'index': block.index,
                'text': block.text[:50]
            })
    
    return issues

def generate_report(file_path: Path, blocks: List[SubtitleBlock]) -> Dict[str, any]:
    """Génère un rapport complet de qualité."""
    print(f"\n📊 Analyse de qualité: {file_path.name}")
    print("=" * 60)
    
    # Analyses
    timing_issues = analyze_timing_issues(blocks)
    reading_speed = analyze_reading_speed(blocks)
    formatting = analyze_formatting(blocks)
    speakers = analyze_speakers(blocks)
    translation = analyze_translation_quality(blocks)
    
    # Calcul du score de qualité
    total_issues = (
        len(timing_issues['overlaps']) +
        len(timing_issues['too_short']) +
        len(timing_issues['too_long']) +
        len(reading_speed['too_fast']) +
        len(formatting['long_lines']) +
        len(formatting['too_many_lines']) +
        len(translation['errors']) +
        len(translation['untranslated'])
    )
    
    quality_score = max(0, 100 - (total_issues * 2))  # -2 points par problème
    
    report = {
        'file': str(file_path),
        'total_subtitles': len(blocks),
        'total_duration': round(blocks[-1].end_seconds if blocks else 0, 1),
        'quality_score': quality_score,
        'timing': timing_issues,
        'reading_speed': reading_speed,
        'formatting': formatting,
        'speakers': speakers,
        'translation': translation
    }
    
    # Affichage du résumé
    print(f"🎯 Score de qualité: {quality_score}/100")
    print(f"📝 Total sous-titres: {len(blocks)}")
    print(f"⏱️  Durée totale: {report['total_duration']}s")
    
    if speakers['num_speakers'] > 0:
        print(f"\n👥 Locuteurs: {speakers['num_speakers']}")
        for speaker, time in speakers['speaker_time'].items():
            percentage = (time / report['total_duration'] * 100) if report['total_duration'] > 0 else 0
            print(f"   {speaker}: {time}s ({percentage:.1f}%)")
    
    print(f"\n📈 Vitesse de lecture:")
    print(f"   Moyenne: {reading_speed['statistics']['avg_cps']:.1f} car/s")
    print(f"   Maximum: {reading_speed['statistics']['max_cps']:.1f} car/s")
    
    # Problèmes principaux
    print(f"\n⚠️  Problèmes détectés:")
    if timing_issues['overlaps']:
        print(f"   - {len(timing_issues['overlaps'])} chevauchements")
    if reading_speed['too_fast']:
        print(f"   - {len(reading_speed['too_fast'])} sous-titres trop rapides")
    if formatting['long_lines']:
        print(f"   - {len(formatting['long_lines'])} lignes trop longues")
    if translation['errors']:
        print(f"   - {len(translation['errors'])} erreurs de traduction")
    
    return report

def main():
    """Fonction principale."""
    if len(sys.argv) < 2:
        print("Usage: python analyze_quality.py <fichier.srt> [--json]")
        sys.exit(1)
    
    file_path = Path(sys.argv[1])
    output_json = '--json' in sys.argv
    
    if not file_path.exists():
        print(f"❌ Fichier non trouvé: {file_path}")
        sys.exit(1)
    
    # Parser le fichier
    try:
        blocks = parse_srt_file(file_path)
        if not blocks:
            print("❌ Aucun sous-titre trouvé dans le fichier")
            sys.exit(1)
        
        # Générer le rapport
        report = generate_report(file_path, blocks)
        
        # Sortie JSON si demandé
        if output_json:
            output_file = file_path.with_suffix('.quality.json')
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            print(f"\n💾 Rapport sauvegardé: {output_file}")
        
        # Recommandations
        print("\n💡 Recommandations:")
        if report['quality_score'] >= 90:
            print("   ✅ Excellente qualité, prêt pour diffusion")
        elif report['quality_score'] >= 70:
            print("   ⚠️ Bonne qualité, quelques ajustements recommandés")
        else:
            print("   ❌ Qualité insuffisante, révision nécessaire")
        
        if report['reading_speed']['statistics']['avg_cps'] > 18:
            print("   - Réduire la vitesse de lecture moyenne")
        if report['speakers']['num_speakers'] == 0:
            print("   - Considérer l'ajout de la diarisation des locuteurs")
        
    except Exception as e:
        print(f"❌ Erreur: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
